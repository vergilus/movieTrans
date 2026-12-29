from movietrans.core.models import M1Output
from movietrans.core.pipeline import Stage, StageContext


class M1PreprocessStage(Stage):
    name = "m1"
    output_model = M1Output
    input_stages = ()

    def process(self, ctx: StageContext, inputs: dict) -> M1Output:
        raise NotImplementedError("M1 媒体预处理 尚未实现")
