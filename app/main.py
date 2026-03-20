import json
import logging
from uuid import uuid4
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.config import get_settings
from app.errors import (
    ResponseParseError,
    UpstreamAPIError,
    UpstreamTimeoutError,
)
from app.schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    Message,
    ProfileSummaryPayload,
    ProfileSummaryRequest,
    ProfileSummaryResponse,
)
from app.services.llm_client import LLMClient, create_llm_client
from app.services.persona_loader import PersonaLoader

logger = logging.getLogger(__name__)


def _extract_text(model_response: dict) -> str:
    choices = model_response.get("choices") or []
    if not choices:
        raise ResponseParseError("Model response has no choices")

    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()

    # Some providers return content blocks like: [{"type": "text", "text": "..."}]
    if isinstance(content, list):
        text_parts: list[str] = []
        for item in content:
            if not isinstance(item, dict):
                continue
            text = item.get("text")
            if isinstance(text, str) and text.strip():
                text_parts.append(text.strip())
        if text_parts:
            return "\n".join(text_parts)

    raise ResponseParseError("Model response content is empty")


def _to_message_dict(messages: list[Message]) -> list[dict[str, str]]:
    return [{"role": m.role, "content": m.content} for m in messages]


def _build_profile_prompt(output_language: str) -> str:
    return (
        "You are a user profile analyst. "
        "Given the full conversation history, infer stable user traits and preferences. "
        "Return ONLY valid JSON with the exact schema: "
        '{"profile_json":{"tags":[],"preferences":[],"communication_style":"",'
        '"goals":[],"risks":[],"evidence":[]},"profile_report":""}. '
        "Do not use markdown, do not use code fences, and do not add extra text. "
        f"Write profile_report in {output_language}."
    )


def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```") and cleaned.endswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 3:
            return "\n".join(lines[1:-1]).strip()
    return cleaned


def _extract_json_objects(text: str) -> list[str]:
    objects: list[str] = []
    start = -1
    in_string = False
    escape = False
    depth = 0

    for idx, ch in enumerate(text):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == "{":
            if depth == 0:
                start = idx
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start >= 0:
                    objects.append(text[start : idx + 1])
                    start = -1

    return objects


def _loads_best_effort_json_objects(text: str) -> list[dict]:
    candidates: list[str] = []
    raw = text.strip()
    if raw:
        candidates.append(raw)

    stripped = _strip_code_fence(raw)
    if stripped and stripped not in candidates:
        candidates.append(stripped)

    for extracted in _extract_json_objects(stripped):
        if extracted not in candidates:
            candidates.append(extracted)

    objects: list[dict] = []
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue

        if isinstance(parsed, dict):
            objects.append(parsed)
            continue

        # Handle model output where JSON is double-encoded as a string.
        if isinstance(parsed, str):
            try:
                parsed2 = json.loads(parsed)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed2, dict):
                objects.append(parsed2)

    if not objects:
        raise ResponseParseError("Summary is not valid JSON")
    return objects


def _parse_summary_payload(text: str) -> tuple[ProfileSummaryPayload, str]:
    for data in _loads_best_effort_json_objects(text):
        if "profile_json" not in data or "profile_report" not in data:
            continue

        try:
            profile_json = ProfileSummaryPayload.model_validate(data["profile_json"])
        except Exception:
            continue

        profile_report = data["profile_report"]
        if not isinstance(profile_report, str) or not profile_report.strip():
            continue

        return profile_json, profile_report.strip()

    raise ResponseParseError("Summary JSON missing required keys")


def _new_error_id() -> str:
    return uuid4().hex[:8]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    persona_loader = PersonaLoader(settings.persona_file_path)
    persona = persona_loader.load()

    client = create_llm_client(
        provider=settings.llm_provider,
        api_key=settings.resolved_api_key,
        base_url=settings.resolved_base_url,
        timeout_seconds=settings.resolved_timeout_seconds,
        model_name=settings.model_name,
    )

    app.state.settings = settings
    app.state.persona = persona
    app.state.llm_client = client

    logger.info(
        "Application started with provider=%s model=%s",
        settings.llm_provider,
        settings.model_name,
    )
    try:
        yield
    finally:
        await client.aclose()


app = FastAPI(title="Conversation Service", version="0.1.0", lifespan=lifespan)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    client: LLMClient = app.state.llm_client
    persona: str = app.state.persona

    prompt_messages = [{"role": "system", "content": persona}] + _to_message_dict(req.messages)

    try:
        raw = await client.create_chat_completion(
            messages=prompt_messages,
            temperature=req.temperature,
            max_tokens=req.max_tokens,
        )
        reply = _extract_text(raw)
    except UpstreamTimeoutError as exc:
        error_id = _new_error_id()
        logger.warning("Upstream timeout error_id=%s detail=%s", error_id, exc)
        raise HTTPException(
            status_code=504,
            detail=f"Upstream model service timed out (error_id={error_id})",
        ) from exc
    except UpstreamAPIError as exc:
        error_id = _new_error_id()
        logger.warning("Upstream API error_id=%s detail=%s", error_id, exc.message)
        raise HTTPException(
            status_code=502,
            detail=f"Upstream model service error (error_id={error_id})",
        ) from exc
    except ResponseParseError as exc:
        error_id = _new_error_id()
        logger.warning("Response parse error_id=%s detail=%s", error_id, exc)
        raise HTTPException(
            status_code=502,
            detail=f"Model response parsing failed (error_id={error_id})",
        ) from exc

    return ChatResponse(
        reply=reply,
        model=client.model_name,
        usage=raw.get("usage"),
        session_id=req.session_id,
    )


@app.post("/profile-summary", response_model=ProfileSummaryResponse)
async def profile_summary(req: ProfileSummaryRequest) -> ProfileSummaryResponse:
    client: LLMClient = app.state.llm_client

    instruction = _build_profile_prompt(req.output_language)
    prompt_messages = [{"role": "system", "content": instruction}] + _to_message_dict(req.messages)

    try:
        raw = await client.create_chat_completion(
            messages=prompt_messages,
            temperature=0,
        )
        text = _extract_text(raw)
        try:
            profile_json, profile_report = _parse_summary_payload(text)
        except ResponseParseError:
            retry_messages = prompt_messages + [
                {
                    "role": "system",
                    "content": (
                        "Your previous answer was invalid. "
                        "Return ONLY a raw JSON object that matches the required schema. "
                        "No markdown and no code fences."
                    ),
                }
            ]
            raw = await client.create_chat_completion(
                messages=retry_messages,
                temperature=0,
            )
            text = _extract_text(raw)
            profile_json, profile_report = _parse_summary_payload(text)
    except UpstreamTimeoutError as exc:
        error_id = _new_error_id()
        logger.warning("Upstream timeout error_id=%s detail=%s", error_id, exc)
        raise HTTPException(
            status_code=504,
            detail=f"Upstream model service timed out (error_id={error_id})",
        ) from exc
    except UpstreamAPIError as exc:
        error_id = _new_error_id()
        logger.warning("Upstream API error_id=%s detail=%s", error_id, exc.message)
        raise HTTPException(
            status_code=502,
            detail=f"Upstream model service error (error_id={error_id})",
        ) from exc
    except ResponseParseError as exc:
        error_id = _new_error_id()
        logger.warning("Summary parse error_id=%s detail=%s", error_id, exc)
        raise HTTPException(
            status_code=502,
            detail=f"Structured summary parsing failed (error_id={error_id})",
        ) from exc

    return ProfileSummaryResponse(
        profile_json=profile_json,
        profile_report=profile_report,
        model=client.model_name,
        usage=raw.get("usage"),
    )
