from movietrans.core.models import M5Output
from movietrans.core.pipeline import Stage, StageContext


class M5TranslateStage(Stage):
    name = "m5"
    output_model = M5Output
    input_stages = ("m3", "m4")

    def process(self, ctx: StageContext, inputs: dict) -> M5Output:
        raise NotImplementedError("M5 上下文翻译 尚未实现")
