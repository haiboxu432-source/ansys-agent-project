"""
堆叠双板装配体问题模板 (阶段 2 - 第三个问题类型)

第一个真正意义上的装配体(多零件 + 接触面)。
单零件求解的核心模板 ProblemTemplate 接口完全沿用,
新增的复杂度都隐藏在 stacked_plates.apdl 模板里。

几何: 两块矩形板沿 Z 方向堆叠, 中间 0.5mm 间隙, bonded 接触
  固定端 = 下板底面
  受力端 = 上板顶面
  接触面 = 下板顶面 / 上板底面 (绑定)
"""
from typing import Dict, Any
from problems.base import ProblemTemplate
from tools.apdl_generator import generate_apdl


class StackedPlates(ProblemTemplate):
    """堆叠双板装配体 (bonded 接触)"""

    name = "stacked_plates"
    display_name = "堆叠双板装配"
    description = (
        "由两块矩形板沿厚度方向堆叠组成的装配体, 板与板之间是 bonded 接触"
        "(类似焊接或胶接, 永久绑定不分离)。"
        "下板底面固定, 上板顶面受力, 力通过接触面从上板传递到下板。"
        "适用场景: 焊接板组合、胶接结构、层压板的工程应力分析。"
        "这是系统支持的第一个装配体问题类型。"
        "当用户提到 '装配'、'堆叠'、'两块板焊在一起'、'双板'、'层压板' 等时使用。"
    )

    _APDL_TEMPLATE = "stacked_plates"

    # ---- 默认参数 (SI 单位, 米/帕) ----
    _DEFAULTS = {
        "plate_l":   0.10,      # 板长 100mm
        "plate_w":   0.06,      # 板宽 60mm
        "t_bot":     0.005,     # 下板厚 5mm
        "t_top":     0.005,     # 上板厚 5mm
        "gap":       0.0005,    # 间隙 0.5mm (bonded 接触, 不影响物理)
        "e_mod":     2.1e11,    # 结构钢
        "nu":        0.3,
        "load_pres": -5.0e6,    # 上板顶面拉力 5 MPa
        "mesh_size": 0.008,     # 网格 8mm
    }

    # ---- 可优化参数 ----
    # 注意: gap 不建议优化(它只是几何技巧, 不是物理量)
    _OPTIMIZABLE = {
        "t_bot":     (0.003, 0.015),   # 下板厚 3-15mm
        "t_top":     (0.003, 0.015),   # 上板厚 3-15mm
        "plate_l":   (0.05,  0.20),    # 板长可变
        "load_pres": (-3.0e7, -1.0e6),
    }

    def generate_apdl(self, params: Dict[str, Any]) -> str:
        return generate_apdl(self._APDL_TEMPLATE, params)

    def default_params(self) -> Dict[str, Any]:
        return dict(self._DEFAULTS)

    def optimizable_params(self) -> Dict[str, tuple]:
        return dict(self._OPTIMIZABLE)
    
    def detect_features(self, params: dict, result: dict = None) -> list:
        """阶段 A: 返回本次涉及的特征 ID."""
        return [
            "F03_weld_joint",
            "F07_constrained_edge",
            "F08_thin_plate",
            "F10_mesh_adequacy",
        ]