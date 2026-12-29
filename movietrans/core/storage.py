from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from movietrans.core.ids import content_hash
from movietrans.core.models import Envelope, FilmNote, InputRef
from movietrans.infra.schemas_io import read_json, write_json

T = TypeVar("T", bound=BaseModel)


class WorkspaceRepository:
    def __init__(self, root: Path | str = "workspace"):
        self.root = Path(root)

    def movie_dir(self, movie_id: str) -> Path:
        return self.root / movie_id

    def run_dir(self, movie_id: str, run_id: str) -> Path:
        return self.movie_dir(movie_id) / "runs" / run_id

    def artifact_path(self, movie_id: str, run_id: str, stage: str) -> Path:
        return self.run_dir(movie_id, run_id) / stage / "artifact.json"

    def manifest_path(self, movie_id: str, run_id: str) -> Path:
        return self.run_dir(movie_id, run_id) / "manifest.json"

    def rel_path(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.root))
        except ValueError:
            return str(path)

    def resolve_ref(self, ref: str) -> Path:
        p = Path(ref)
        return p if p.is_absolute() else self.root / p

    def save_artifact(
        self,
        movie_id: str,
        run_id: str,
        stage: str,
        payload: BaseModel,
        input_refs: dict[str, InputRef] | None = None,
        config_hash: str = "",
        note_version: str | None = None,
    ) -> tuple[Path, str]:
        payload_hash = content_hash(payload)
        envelope = Envelope(
            stage=stage,
            movie_id=movie_id,
            run_id=run_id,
            inputs=input_refs or {},
            note_version=note_version,
            config_hash=config_hash,
            payload_sha256=payload_hash,
            payload=payload.model_dump(mode="json"),
        )
        path = self.artifact_path(movie_id, run_id, stage)
        write_json(path, envelope)
        self._update_manifest_entry(
            movie_id,
            run_id,
            stage,
            {
                "status": "completed",
                "artifact": self.rel_path(path),
                "payload_sha256": payload_hash,
                "config_hash": config_hash,
                "note_version": note_version,
            },
        )
        return path, payload_hash

    def load_envelope(self, movie_id: str, run_id: str, stage: str) -> Envelope:
        return Envelope.model_validate(
            read_json(self.artifact_path(movie_id, run_id, stage))
        )

    def load_payload(
        self, movie_id: str, run_id: str, stage: str, model_cls: type[T]
    ) -> tuple[T, Envelope]:
        env = self.load_envelope(movie_id, run_id, stage)
        return model_cls.model_validate(env.payload), env

    def has_artifact(self, movie_id: str, run_id: str, stage: str) -> bool:
        return self.artifact_path(movie_id, run_id, stage).is_file()

    def get_manifest(self, movie_id: str, run_id: str) -> dict:
        path = self.manifest_path(movie_id, run_id)
        if not path.is_file():
            return {"movie_id": movie_id, "run_id": run_id, "stages": {}}
        return read_json(path)

    def set_stage_status(
        self, movie_id: str, run_id: str, stage: str, status: str, error: str | None = None
    ) -> None:
        manifest = self.get_manifest(movie_id, run_id)
        entry = manifest["stages"].get(stage, {})
        entry["status"] = status
        if error is not None:
            entry["error"] = error
        manifest["stages"][stage] = entry
        write_json(self.manifest_path(movie_id, run_id), manifest)

    def _update_manifest_entry(
        self, movie_id: str, run_id: str, stage: str, fields: dict
    ) -> None:
        manifest = self.get_manifest(movie_id, run_id)
        entry = manifest["stages"].get(stage, {})
        entry.update(fields)
        manifest["stages"][stage] = entry
        write_json(self.manifest_path(movie_id, run_id), manifest)

    def save_note(self, movie_id: str, note: FilmNote) -> Path:
        path = self.movie_dir(movie_id) / "notes" / f"{note.note_version}.json"
        write_json(path, note)
        return path

    def load_note(self, movie_id: str, note_version: str) -> FilmNote:
        path = self.movie_dir(movie_id) / "notes" / f"{note_version}.json"
        return FilmNote.model_validate(read_json(path))
