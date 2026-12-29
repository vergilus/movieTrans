from movietrans.core.models import M2Output
from movietrans.core.pipeline import Stage, StageContext


class M2ASRStage(Stage):
    name = "m2"
    output_model = M2Output
    input_stages = ("m1",)

    def process(self, ctx: StageContext, inputs: dict) -> M2Output:
        raise NotImplementedError("M2 语音识别与时间对齐 尚未实现")
