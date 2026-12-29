from movietrans.core.models import M8Output
from movietrans.core.pipeline import Stage, StageContext


class M8ExportStage(Stage):
    name = "m8"
    output_model = M8Output
    input_stages = ("m6", "m7")

    def process(self, ctx: StageContext, inputs: dict) -> M8Output:
        raise NotImplementedError("M8 导出与视频合成 尚未实现")
