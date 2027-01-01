from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field

SCHEMA_VERSION = 1


class ConfirmationStatus(str, Enum):
    CANDIDATE = "candidate"
    CONFIRMED = "confirmed"


class InputRef(BaseModel):
    path: str
    sha256: str


class Envelope(BaseModel):
    stage: str
    schema_version: int = SCHEMA_VERSION
    movie_id: str
    run_id: str
    inputs: dict[str, InputRef] = Field(default_factory=dict)
    note_version: Optional[str] = None
    config_hash: str = ""
    payload_sha256: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    payload: Any


class TimeRange(BaseModel):
    start: float
    end: float


class WordTimestamp(BaseModel):
    text: str
    start: float
    end: float
    confidence: Optional[float] = None


class AudioSegment(BaseModel):
    segment_id: str
    audio_path: str
    time_range: TimeRange
    overlap_with_prev: float = 0.0
    speaker_ids: list[str] = Field(default_factory=list)
    overlap_speech: bool = False


class SpeakerProfile(BaseModel):
    speaker_id: str
    acoustic_description: str = ""
    activity_ranges: list[TimeRange] = Field(default_factory=list)
    evidence_segment_ids: list[str] = Field(default_factory=list)


class M1Output(BaseModel):
    segments: list[AudioSegment] = Field(default_factory=list)
    speakers: list[SpeakerProfile] = Field(default_factory=list)
    audio_track_path: str = ""
    source_path: str = ""
    original_audio_path: str = ""
    enhanced_audio_path: Optional[str] = None
    audio_size_bytes: int = 0
    audio_budget_bytes: int = 0
    lossless_original: bool = False
    selected_audio_stream: dict[str, Any] = Field(default_factory=dict)
    available_audio_streams: list[dict[str, Any]] = Field(default_factory=list)
    quality_report: dict[str, Any] = Field(default_factory=dict)


class ASRResult(BaseModel):
    segment_id: str
    text: str
    words: list[WordTimestamp] = Field(default_factory=list)
    confidence: Optional[float] = None
    flags: list[str] = Field(default_factory=list)


class M2Output(BaseModel):
    results: list[ASRResult] = Field(default_factory=list)


class Utterance(BaseModel):
    utterance_id: str
    text_raw: str
    text: str
    speaker_id: Optional[str] = None
    speaker_ids: list[str] = Field(default_factory=list)
    start: float
    end: float
    segment_ids: list[str] = Field(default_factory=list)
    word_refs: list[int] = Field(default_factory=list)
    overlap_speech: bool = False
    attribution_uncertain: bool = False
    flags: list[str] = Field(default_factory=list)


class M3Output(BaseModel):
    utterances: list[Utterance] = Field(default_factory=list)


class SpeakerNote(BaseModel):
    speaker_id: str
    acoustic_description: str = ""
    gender: Optional[str] = None
    gender_status: ConfirmationStatus = ConfirmationStatus.CANDIDATE
    character_name: Optional[str] = None
    character_status: ConfirmationStatus = ConfirmationStatus.CANDIDATE
    relations: list[str] = Field(default_factory=list)
    forms_of_address: list[str] = Field(default_factory=list)
    style_rules: list[str] = Field(default_factory=list)
    evidence_segment_ids: list[str] = Field(default_factory=list)


class TermEntry(BaseModel):
    source: str
    target: str
    status: ConfirmationStatus = ConfirmationStatus.CANDIDATE


class FilmNote(BaseModel):
    note_version: str
    background_and_style: str = ""
    plot_summary: str = ""
    speakers: list[SpeakerNote] = Field(default_factory=list)
    terms: list[TermEntry] = Field(default_factory=list)
    translation_memory: list[str] = Field(default_factory=list)
    candidates: list[dict[str, Any]] = Field(default_factory=list)


class M4Output(BaseModel):
    note: FilmNote
    knowledge_candidates: list[dict[str, Any]] = Field(default_factory=list)


class Translation(BaseModel):
    utterance_id: str
    text: str
    note_version: str
    flags: list[str] = Field(default_factory=list)


class M5Output(BaseModel):
    translations: list[Translation] = Field(default_factory=list)
    knowledge_candidates: list[dict[str, Any]] = Field(default_factory=list)


class SubtitleItem(BaseModel):
    subtitle_id: str
    start: float
    end: float
    text: str
    utterance_ids: list[str] = Field(default_factory=list)
    speaker_ids: list[str] = Field(default_factory=list)
    debug_label: Optional[str] = None
    track: int = 0


class M6Output(BaseModel):
    items: list[SubtitleItem] = Field(default_factory=list)


class QCIssue(BaseModel):
    rule: str
    severity: str = "warning"
    utterance_ids: list[str] = Field(default_factory=list)
    segment_ids: list[str] = Field(default_factory=list)
    detail: str = ""
    review_status: ConfirmationStatus = ConfirmationStatus.CANDIDATE


class M7Output(BaseModel):
    issues: list[QCIssue] = Field(default_factory=list)
    passed: bool = True


class ExportRecord(BaseModel):
    format: str
    output_path: str
    bilingual: bool = False
    show_speaker_labels: bool = False
    note_version: Optional[str] = None


class M8Output(BaseModel):
    exports: list[ExportRecord] = Field(default_factory=list)
