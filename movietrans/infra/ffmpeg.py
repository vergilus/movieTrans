import shutil
import subprocess
from pathlib import Path


class FFmpegAdapter:
    def __init__(self, binary: str = "ffmpeg"):
        self.binary = binary

    def ensure_available(self) -> None:
        if shutil.which(self.binary) is None:
            raise RuntimeError(f"ffmpeg binary not found: {self.binary}")

    def run(self, args: list[str]) -> None:
        self.ensure_available()
        subprocess.run([self.binary, "-y", *args], check=True)

    def extract_audio(self, video_path: Path, audio_path: Path) -> Path:
        raise NotImplementedError("M1 audio extraction parameters to be implemented")

    def mux_subtitles(self, video_path: Path, subtitle_path: Path, out_path: Path) -> Path:
        raise NotImplementedError("M8 video muxing parameters to be implemented")
