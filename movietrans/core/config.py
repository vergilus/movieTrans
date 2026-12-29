from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class AppConfig(BaseModel):
    workspace_root: Path = Path("workspace")
    source_lang: str = "auto"
    target_lang: str = "zh"
    stage_configs: dict[str, dict[str, Any]] = Field(default_factory=dict)
    note_version: str | None = None

    def for_stage(self, stage_name: str) -> dict[str, Any]:
        return self.stage_configs.get(stage_name, {})
