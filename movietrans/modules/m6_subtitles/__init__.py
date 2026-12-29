from movietrans.core.models import M6Output
from movietrans.core.pipeline import Stage, StageContext


class M6SubtitlesStage(Stage):
    name = "m6"
    output_model = M6Output
    input_stages = ("m3", "m5")

    def process(self, ctx: StageContext, inputs: dict) -> M6Output:
        raise NotImplementedError("M6 字幕编排与时间轴 尚未实现")
