import shutil
from pathlib import Path
from typing import Any

from movietrans.core.ids import content_hash
from movietrans.core.models import M1Output
from movietrans.core.pipeline import Stage, StageContext
from movietrans.infra.ffmpeg import FFmpegAdapter
from movietrans.modules.m1_preprocess.quality import (
    build_pre_filters,
    diagnose_quality,
    loudnorm_first_pass,
    loudnorm_second_filter,
    measure_metrics,
)


class M1PreprocessStage(Stage):
    name = "m1"
    output_model = M1Output
    input_stages = ()

    def fingerprint(self, ctx: StageContext) -> str:
        options = ctx.config.for_stage(self.name)
        stat = Path(str(options.get("input_path", ""))).expanduser()
        st = stat.stat() if stat.is_file() else None
        return content_hash({"config": options, "source_size": st.st_size if st else None, "source_mtime_ns": st.st_mtime_ns if st else None})

    def _source_path(self, ctx: StageContext, options: dict[str, Any]) -> Path:
        raw = options.get("input_path")
        if not raw:
            raise ValueError("M1 需要输入视频路径：请使用 --input <视频文件>，或在 stage_configs.m1.input_path 中配置")
        source = Path(raw).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"input video not found: {source}")
        return source.resolve()

    def process(self, ctx: StageContext, inputs: dict) -> M1Output:
        options = ctx.config.for_stage(self.name)
        source = self._source_path(ctx, options)
        source_size = source.stat().st_size
        max_ratio = float(options.get("max_audio_ratio", 0.10))
        budget_bytes = int(source_size * max_ratio)

        ffmpeg = FFmpegAdapter(str(options.get("ffmpeg_binary", "ffmpeg")), str(options.get("ffprobe_binary", "ffprobe")))
        stream_index_opt = options.get("audio_stream_index")
        stream = ffmpeg.pick_audio_stream(source, int(stream_index_opt) if stream_index_opt is not None else None)
        stream_index = int(stream["index"])
        sample_rate = int(stream.get("sample_rate") or 48000)
        source_channels = int(stream.get("channels") or 2)
        channels = int(options["channels"]) if options.get("channels") else min(source_channels, 2)
        duration = float((ffmpeg.probe(source).get("format") or {}).get("duration") or stream.get("duration") or 0.0)

        out_dir = ctx.repo.run_dir(ctx.movie_id, ctx.run_id) / self.name
        tmp_dir = out_dir / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        for stale in [out_dir / "audio_track.ogg", out_dir / "original_audio.mka", *tmp_dir.iterdir()]:
            if stale.is_file():
                stale.unlink()
        copy_path = ffmpeg.extract_audio_copy(source, tmp_dir / "original_audio.mka", stream_index)
        copy_size = copy_path.stat().st_size

        metrics = measure_metrics(ffmpeg, copy_path, duration)
        issues = diagnose_quality(metrics, options)
        policy = str(options.get("enhance", "auto")).lower()
        if policy not in {"auto", "always", "off"}:
            raise ValueError(f"unsupported m1.enhance policy: {policy}")
        kinds = {i["type"] for i in issues}
        need_loudnorm = policy == "always" or bool(kinds & {"low_loudness", "high_loudness", "wide_dynamic_range", "clipping"})
        pre_filters = build_pre_filters(issues) if policy != "off" else []
        if policy == "always" and not pre_filters:
            pre_filters = ["highpass=f=20:p=2"]

        need_enhance = policy != "off" and (bool(pre_filters) or need_loudnorm)
        must_compress = copy_size > budget_bytes
        lossless_original = not need_enhance and not must_compress
        encoded_bitrate: int | None = None

        if lossless_original:
            final_audio = out_dir / "original_audio.mka"
            copy_path.replace(final_audio)
        else:
            preferred = 64_000 if channels <= 1 else 160_000 if channels == 2 else 192_000
            bitrate_cap = int(budget_bytes * 8 * 0.80 / max(duration, 1.0))
            bitrate = min(int(options.get("opus_bitrate", preferred)), bitrate_cap)
            tmp_audio, final_audio = tmp_dir / "audio_track.ogg", out_dir / "audio_track.ogg"
            chain = ",".join(pre_filters)
            if need_enhance and need_loudnorm:
                measured = loudnorm_first_pass(ffmpeg, copy_path, pre_filters, options)
                linear = float(measured["LRA"]) <= float(measured["target_LRA"]) + 1.0
                chain = loudnorm_second_filter(pre_filters, measured, linear)
            for _ in range(6):
                ffmpeg.encode_opus(source, tmp_audio, bitrate, stream_index, chain, sample_rate, channels)
                size = tmp_audio.stat().st_size
                if size <= budget_bytes:
                    encoded_bitrate = bitrate
                    break
                bitrate = max(6_000, int(bitrate * budget_bytes / size * 0.85))
            else:
                raise RuntimeError(f"audio output {tmp_audio.stat().st_size} bytes exceeds budget {budget_bytes} bytes")
            tmp_audio.replace(final_audio)
        shutil.rmtree(tmp_dir, ignore_errors=True)

        final_size = final_audio.stat().st_size
        if final_size > budget_bytes:
            raise RuntimeError(f"audio size {final_size} exceeds {max_ratio:.1%} budget {budget_bytes}")
        after_metrics = measure_metrics(ffmpeg, final_audio, duration)
        enhanced_path = final_audio if need_enhance else None
        audio_info = {
            "stream_index": stream_index,
            "codec_name": stream.get("codec_name"),
            "sample_rate": sample_rate,
            "channels": source_channels,
            "channel_layout": stream.get("channel_layout"),
            "language": (stream.get("tags") or {}).get("language"),
        }
        streams_summary = [
            {
                "stream_index": int(s["index"]),
                "codec_name": s.get("codec_name"),
                "channels": s.get("channels"),
                "language": (s.get("tags") or {}).get("language"),
            }
            for s in ffmpeg.audio_streams(source)
        ]
        quality_report = {
            "metrics": metrics,
            "issues": issues,
            "enhance_policy": policy,
            "enhanced": need_enhance,
            "applied_filters": chain.split(",") if not lossless_original and chain else [],
            "lossless_original": lossless_original,
            "original_stream_copy_bytes": copy_size,
            "opus_bitrate_bps": encoded_bitrate,
            "max_audio_ratio": max_ratio,
            "after_metrics": after_metrics,
        }
        return M1Output(
            segments=[],
            speakers=[],
            audio_track_path=ctx.repo.rel_path(final_audio),
            source_path=str(source),
            original_audio_path=ctx.repo.rel_path(final_audio) if lossless_original else "",
            enhanced_audio_path=ctx.repo.rel_path(enhanced_path) if enhanced_path else None,
            audio_size_bytes=final_size,
            audio_budget_bytes=budget_bytes,
            lossless_original=lossless_original,
            selected_audio_stream=audio_info,
            available_audio_streams=streams_summary,
            quality_report=quality_report,
        )
