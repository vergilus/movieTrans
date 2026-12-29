from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from movietrans.core.config import AppConfig
from movietrans.core.ids import content_hash
from movietrans.core.models import InputRef
from movietrans.core.storage import WorkspaceRepository


@dataclass
class StageContext:
    movie_id: str
    run_id: str
    repo: WorkspaceRepository
    config: AppConfig

    @property
    def note_version(self) -> str | None:
        return self.config.note_version


class Stage(ABC):
    name: str
    output_model: type[BaseModel]
    input_stages: tuple[str, ...] = ()

    @abstractmethod
    def process(self, ctx: StageContext, inputs: dict[str, BaseModel]) -> BaseModel:
        raise NotImplementedError

    def input_refs(self, ctx: StageContext) -> dict[str, InputRef]:
        refs: dict[str, InputRef] = {}
        for up in self.input_stages:
            env = ctx.repo.load_envelope(ctx.movie_id, ctx.run_id, up)
            refs[up] = InputRef(
                path=ctx.repo.rel_path(
                    ctx.repo.artifact_path(ctx.movie_id, ctx.run_id, up)
                ),
                sha256=env.payload_sha256,
            )
        return refs

    def fingerprint(self, ctx: StageContext) -> str:
        refs = self.input_refs(ctx)
        return content_hash(
            {
                "inputs": {k: v.sha256 for k, v in refs.items()},
                "config": ctx.config.for_stage(self.name),
                "note_version": ctx.note_version,
                "output_model": self.output_model.__name__,
            }
        )

    def execute(self, ctx: StageContext) -> tuple[Any, str]:
        for up in self.input_stages:
            if not ctx.repo.has_artifact(ctx.movie_id, ctx.run_id, up):
                raise RuntimeError(f"stage {self.name} missing upstream artifact: {up}")
        ctx.repo.set_stage_status(ctx.movie_id, ctx.run_id, self.name, "running")
        try:
            inputs = {
                up: ctx.repo.load_payload(
                    ctx.movie_id, ctx.run_id, up, self._upstream_model(up)
                )[0]
                for up in self.input_stages
            }
            raw_output = self.process(ctx, inputs)
            output = self.output_model.model_validate(raw_output)
            refs = self.input_refs(ctx)
            fp = self.fingerprint(ctx)
            path, payload_hash = ctx.repo.save_artifact(
                ctx.movie_id,
                ctx.run_id,
                self.name,
                output,
                input_refs=refs,
                config_hash=fp,
                note_version=ctx.note_version,
            )
            return output, payload_hash
        except Exception as exc:
            ctx.repo.set_stage_status(
                ctx.movie_id, ctx.run_id, self.name, "failed", error=str(exc)
            )
            raise

    def _upstream_model(self, up: str) -> type[BaseModel]:
        raise KeyError(f"upstream model for {up} not registered")


class Pipeline:
    def __init__(
        self, stages: list[Stage], upstream_models: dict[str, type[BaseModel]] | None = None
    ):
        self.stages = {s.name: s for s in stages}
        self.upstream_models = dict(upstream_models or {})
        for s in self.stages.values():
            bound = self._bind_models(s)
            s._upstream_model = bound  # type: ignore[method-assign]

    def _bind_models(self, stage: Stage):
        def _lookup(up: str) -> type[BaseModel]:
            if up in self.upstream_models:
                return self.upstream_models[up]
            if up in self.stages:
                return self.stages[up].output_model
            raise KeyError(f"unknown upstream stage {up}")

        return _lookup

    def plan(self, targets: list[str] | None = None) -> list[Stage]:
        requested = list(targets) if targets else list(self.stages.keys())
        needed: set[str] = set()

        def visit(name: str) -> None:
            if name not in self.stages:
                raise KeyError(f"stage not registered: {name}")
            if name in needed:
                return
            needed.add(name)
            for up in self.stages[name].input_stages:
                visit(up)

        for t in requested:
            visit(t)
        ordered: list[Stage] = []
        visited: set[str] = set()

        def topo(name: str) -> None:
            if name in visited:
                return
            for up in self.stages[name].input_stages:
                if up in needed:
                    topo(up)
            visited.add(name)
            ordered.append(self.stages[name])

        for name in self.stages:
            if name in needed:
                topo(name)
        return ordered

    def run(
        self,
        ctx: StageContext,
        targets: list[str] | None = None,
        force: bool = False,
    ) -> dict[str, str]:
        results: dict[str, str] = {}
        for stage in self.plan(targets):
            record = ctx.repo.get_manifest(ctx.movie_id, ctx.run_id)["stages"].get(
                stage.name, {}
            )
            current_fp = (
                stage.fingerprint(ctx)
                if all(
                    ctx.repo.has_artifact(ctx.movie_id, ctx.run_id, up)
                    for up in stage.input_stages
                )
                else None
            )
            can_skip = (
                not force
                and record.get("status") == "completed"
                and current_fp is not None
                and record.get("config_hash") == current_fp
                and ctx.repo.has_artifact(ctx.movie_id, ctx.run_id, stage.name)
            )
            if can_skip:
                results[stage.name] = "skipped"
                continue
            _, payload_hash = stage.execute(ctx)
            results[stage.name] = payload_hash
        return results
