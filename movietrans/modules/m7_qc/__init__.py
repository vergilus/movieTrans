from movietrans.core.models import M7Output
from movietrans.core.pipeline import Stage, StageContext


class M7QCStage(Stage):
    name = "m7"
    output_model = M7Output
    input_stages = ("m2", "m3", "m4", "m5", "m6")

    def process(self, ctx: StageContext, inputs: dict) -> M7Output:
        raise NotImplementedError("M7 质量控制与复核 尚未实现")
