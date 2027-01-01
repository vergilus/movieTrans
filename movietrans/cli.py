import argparse
import json
from pathlib import Path

from movietrans.core.config import AppConfig
from movietrans.core.ids import new_run_id
from movietrans.core.pipeline import Pipeline, StageContext
from movietrans.core.storage import WorkspaceRepository
from movietrans.modules import ALL_STAGES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="movietrans")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="按阶段执行或断点续跑")
    run_p.add_argument("--movie-id", required=True)
    run_p.add_argument("--run-id", default=None)
    run_p.add_argument("--workspace", default="workspace")
    run_p.add_argument("--stages", default=None, help="逗号分隔目标阶段，如 m5,m6")
    run_p.add_argument("--source-lang", default="auto")
    run_p.add_argument("--target-lang", default="zh")
    run_p.add_argument("--note-version", default=None)
    run_p.add_argument("--input", default=None, help="输入视频路径（M1 媒体预处理必填）")
    run_p.add_argument("--audio-stream", type=int, default=None, help="指定音轨的 stream index（默认优先 default 音轨）")
    run_p.add_argument(
        "--audio-enhance",
        choices=["auto", "always", "off"],
        default=None,
        help="音质增强策略：auto 按检测结果处理，always 强制处理，off 仅做无损提取",
    )
    run_p.add_argument("--force", action="store_true")

    st_p = sub.add_parser("status", help="查看某次运行的 manifest")
    st_p.add_argument("--movie-id", required=True)
    st_p.add_argument("--run-id", required=True)
    st_p.add_argument("--workspace", default="workspace")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo = WorkspaceRepository(Path(args.workspace))

    if args.command == "status":
        print(json.dumps(repo.get_manifest(args.movie_id, args.run_id), ensure_ascii=False, indent=2))
        return 0

    if args.command == "run":
        m1_config: dict = {}
        if args.input:
            m1_config["input_path"] = args.input
        if args.audio_stream is not None:
            m1_config["audio_stream_index"] = args.audio_stream
        if args.audio_enhance is not None:
            m1_config["enhance"] = args.audio_enhance
        cfg = AppConfig(
            workspace_root=Path(args.workspace),
            source_lang=args.source_lang,
            target_lang=args.target_lang,
            note_version=args.note_version,
            stage_configs={"m1": m1_config},
        )
        run_id = args.run_id or new_run_id()
        stages = [s.name for s in ALL_STAGES] if not args.stages else None
        pipeline = Pipeline([cls() for cls in ALL_STAGES])
        ctx = StageContext(
            movie_id=args.movie_id, run_id=run_id, repo=repo, config=cfg
        )
        targets = args.stages.split(",") if args.stages else stages
        try:
            results = pipeline.run(ctx, targets=targets, force=args.force)
        except NotImplementedError as exc:
            print(f"run_id={run_id} 阶段尚未实现：{exc}")
            return 2
        print(json.dumps({"run_id": run_id, "results": results}, ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
