# 对话服务

FastAPI service with two endpoints:

- `POST /chat`: 由 OpenRouter 模型 anthropic/claude-sonnet-4.6 驱动的、具有角色感知能力的聊天功能
- `POST /profile-summary`: 将完整的对话历史总结为结构化的用户画像 + 报告

## 模型平台兼容配置

服务支持 OpenAI 兼容协议平台，通过 `.env` 切换：

- `LLM_PROVIDER=openrouter`（默认）或 `openai`
- `LLM_API_KEY=...`
- `LLM_BASE_URL=...`（可选；`openai` 默认 `https://api.openai.com/v1`）
- `MODEL_NAME=...`

说明：旧版 `OPENROUTER_*` 配置仍可继续使用，便于平滑迁移。

## Quick start

```bash
python -m venv .venv
. .venv/Scripts/activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

## API 例子

### 对话

请求体格式：
```json
{
  "session_id": "abc",
  "messages": [
    {"role": "user", "content": "你好，介绍一下你自己"}
  ],
  "temperature": 0.7,
  "max_tokens": 512
}
```

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "abc",
    "messages": [{"role": "user", "content": "你好，介绍一下你自己"}]
  }'
```

返回体格式：
```json
{
  "reply": "你好！我是你的 AI 助手...",
  "model": "anthropic/claude-sonnet-4.6",
  "usage": {
    "prompt_tokens": 120,
    "completion_tokens": 45,
    "total_tokens": 165
  },
  "session_id": "abc"
}
```

### 画像分析

请求体格式：
```json
{
  "messages": [
    {"role": "user", "content": "我在学后端开发"},
    {"role": "assistant", "content": "你偏好什么学习方式？"},
    {"role": "user", "content": "先看例子再自己实践"}
  ],
  "output_language": "zh-CN"
}
```

```bash
curl -X POST http://127.0.0.1:8000/profile-summary \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "我在学后端开发"},
      {"role": "assistant", "content": "你偏好什么学习方式？"},
      {"role": "user", "content": "先看例子再自己实践"}
    ],
    "output_language": "zh-CN"
  }'
```

返回体格式：
```json
{
  "profile_json": {
    "tags": ["self-driven", "goal-oriented"],
    "preferences": ["hands-on examples", "step-by-step guidance"],
    "communication_style": "direct and concise",
    "goals": ["learn backend development"],
    "risks": ["context switching", "inconsistent practice"],
    "evidence": ["用户提到偏好先看例子再实践"]
  },
  "profile_report": "用户目标清晰，偏好通过实例驱动学习，建议给出可执行的阶段计划。",
  "model": "anthropic/claude-sonnet-4.6",
  "usage": {
    "prompt_tokens": 220,
    "completion_tokens": 110,
    "total_tokens": 330
  }
}
```

## 连续对话测试（PowerShell）

项目提供交互脚本 [scripts/chat_loop.ps1](C:/Users/RicherRen/Desktop/work/conversation2/scripts/chat_loop.ps1)，会自动维护 `messages` 历史，实现多轮上下文测试。

运行方式：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\chat_loop.ps1
```

可选参数：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\chat_loop.ps1 `
  -BaseUrl "http://127.0.0.1:8000" `
  -SessionId "demo-session" `
  -Temperature 0.7 `
  -MaxTokens 512
```

默认仅输出 `Assistant` 回复。如需显示 `model/usage`，增加 `-ShowMeta`：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\chat_loop.ps1 -ShowMeta
```

输入 `exit` 可结束会话。

建议验证顺序：
1. `我叫小王，正在学后端`
2. `我刚刚说我叫什么？`
3. `后面都用三点列表回答`
4. `给我一个一周学习计划`
