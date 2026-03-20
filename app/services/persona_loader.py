from pathlib import Path

from app.errors import StartupConfigError


class PersonaLoader:
    def __init__(self, file_path: str):
        self.file_path = Path(file_path)
        self._cached_persona: str | None = None

    def load(self) -> str:
        if not self.file_path.exists():
            raise StartupConfigError(
                f"Persona file does not exist: {self.file_path}"
            )

        content = self.file_path.read_text(encoding="utf-8").strip()
        if not content:
            raise StartupConfigError(
                f"Persona file is empty: {self.file_path}"
            )

        self._cached_persona = content
        return content

    @property
    def persona(self) -> str:
        if self._cached_persona is None:
            raise StartupConfigError("Persona is not loaded")
        return self._cached_persona
