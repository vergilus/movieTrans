from movietrans.core.models import M3Output
from movietrans.core.pipeline import Stage, StageContext


class M3UtterancesStage(Stage):
    name = "m3"
    output_model = M3Output
    input_stages = ("m1", "m2")

    def process(self, ctx: StageContext, inputs: dict) -> M3Output:
        raise NotImplementedError("M3 对白单元构建 尚未实现")
