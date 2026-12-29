from movietrans.core.pipeline import Stage
from movietrans.modules.m1_preprocess import M1PreprocessStage
from movietrans.modules.m2_asr import M2ASRStage
from movietrans.modules.m3_utterances import M3UtterancesStage
from movietrans.modules.m4_notes import M4NotesStage
from movietrans.modules.m5_translate import M5TranslateStage
from movietrans.modules.m6_subtitles import M6SubtitlesStage
from movietrans.modules.m7_qc import M7QCStage
from movietrans.modules.m8_export import M8ExportStage

ALL_STAGES: list[type[Stage]] = [
    M1PreprocessStage,
    M2ASRStage,
    M3UtterancesStage,
    M4NotesStage,
    M5TranslateStage,
    M6SubtitlesStage,
    M7QCStage,
    M8ExportStage,
]

__all__ = ["ALL_STAGES"]
