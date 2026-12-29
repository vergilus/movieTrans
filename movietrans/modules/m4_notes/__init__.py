from movietrans.core.models import M4Output
from movietrans.core.pipeline import Stage, StageContext


class M4NotesStage(Stage):
    name = "m4"
    output_model = M4Output
    input_stages = ("m3",)

    def process(self, ctx: StageContext, inputs: dict) -> M4Output:
        raise NotImplementedError("M4 影片知识库与全局 note 尚未实现")
