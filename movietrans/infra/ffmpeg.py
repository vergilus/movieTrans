import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


class FFmpegAdapter:
    def __init__(self, binary: str = "ffmpeg", ffprobe_binary: str = "ffprobe"):
        self.binary = binary
        self.ffprobe_binary = ffprobe_binary

    def ensure_available(self) -> None:
        for exe in (self.binary, self.ffprobe_binary):
            if shutil.which(exe) is None:
                raise RuntimeError(f"binary not found: {exe}")

    def _exec(self, exe: str, args: list[str], binary: bool = False) -> subprocess.CompletedProcess:
        self.ensure_available()
        proc = subprocess.run(
            [exe, "-hide_banner", *args],
            capture_output=True,
            text=not binary,
            errors=None if binary else "replace",
        )
        if proc.returncode != 0:
            tail = proc.stderr if isinstance(proc.stderr, str) else proc.stderr.decode("utf-8", "replace")
            raise RuntimeError(f"{Path(exe).name} failed ({proc.returncode}): {tail[-3000:]}")
        return proc

    def run(self, args: list[str]) -> subprocess.CompletedProcess:
        return self._exec(self.binary, ["-y", *args])

    def probe(self, media_path: Path) -> dict[str, Any]:
        proc = self._exec(
            self.ffprobe_binary,
            ["-v", "error", "-show_streams", "-show_format", "-of", "json", str(media_path)],
        )
        return json.loads(proc.stdout)

    def audio_streams(self, media_path: Path) -> list[dict[str, Any]]:
        return [s for s in self.probe(media_path).get("streams", []) if s.get("codec_type") == "audio"]

    def pick_audio_stream(self, media_path: Path, stream_index: int | None = None) -> dict[str, Any]:
        streams = self.audio_streams(media_path)
        if stream_index is not None:
            found = next((s for s in streams if int(s["index"]) == stream_index), None)
            if found:
                return found
            raise ValueError(f"audio stream index {stream_index} not found in {media_path}; available: {[int(s['index']) for s in streams]}")
        if not streams:
            raise ValueError(f"no audio stream found in {media_path}")
        return next((s for s in streams if int((s.get("disposition") or {}).get("default", 0)) == 1), streams[0])

    def extract_audio_copy(self, video_path: Path, out_path: Path, stream_index: int) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        self.run(["-i", str(video_path), "-map", f"0:{stream_index}", "-vn", "-c:a", "copy", str(out_path)])
        return out_path

    def encode_opus(
        self,
        input_path: Path,
        out_path: Path,
        bitrate_bps: int,
        stream_index: int | None = None,
        filter_chain: str = "",
        sample_rate: int = 48000,
        channels: int | None = None,
    ) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        args = ["-i", str(input_path)]
        if stream_index is not None:
            args += ["-map", f"0:{stream_index}"]
        args += ["-vn"]
        if filter_chain:
            args += ["-af", filter_chain]
        args += [
            "-c:a", "libopus", "-b:a", str(max(6000, int(bitrate_bps))),
            "-vbr", "on", "-compression_level", "10", "-application", "audio",
            "-ar", str(48000 if sample_rate > 24000 else sample_rate),
        ]
        if channels:
            args += ["-ac", str(channels)]
        self.run([*args, str(out_path)])
        return out_path

    def mux_subtitles(self, video_path: Path, subtitle_path: Path, out_path: Path) -> Path:
        raise NotImplementedError("M8 video muxing parameters to be implemented")
