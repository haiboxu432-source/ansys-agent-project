"""
T 形板组合装配体问题模板 (阶段 2 - 第四个问题类型)

系统支持的第二个装配体, 第一个使用 frictional 接触的装配体。
单零件求解的核心模板 ProblemTemplate 接口完全沿用,
新增的复杂度都隐藏在 t_plates.apdl 模板里。

几何: 一块水平板 + 一块居中立在其上的竖直板, 形成倒 T 形
  固定端 = 水平板底面
  受力端 = 竖直板顶面 (下压)
  接触面 = 竖直板底面 / 水平板顶面 (frictional, μ=0.2)

工况意义:
  在 5 MPa 顶面下压载荷下, frictional 实际不滑移 (纯压无剪),
  行为接近 no-separation。应力集中点是水平板上的"承压区",
  是经典的局部应力问题, 也是 frictional 配方的稳定演示。
"""
from typing import Dict, Any
from problems.base import ProblemTemplate
from tools.apdl_generator import generate_apdl


class TPlates(ProblemTemplate):
    """T 形板组合装配体 (frictional 接触)"""

    name = "t_plates"
    display_name = "T 形板组合装配"
    description = (
        "由一块水平板和一块居中立在其上的竖直板组成的倒 T 形装配体, "
        "板与板之间是 frictional 接触 (干摩擦, μ=0.2, 类似两块零件靠"
        "夹紧或自重相互按压在一起, 而不是焊接/胶接)。"
        "水平板底面固定, 竖直板顶面受下压载荷, 力通过接触面传递。"
        "适用场景: 立柱-底板、机座-基础、压紧式装配的工程应力分析。"
        "这是系统支持的第二个装配体问题类型, 也是第一个使用"
        "frictional 接触 (而非 bonded) 的装配体。"
        "当用户提到 'T 形'、'立柱'、'T 形装配'、'倒 T 形'、"
        "'立板和底板'、'摩擦接触' 等时使用。"
    )

    _APDL_TEMPLATE = "t_plates"

    # ---- 默认参数 (SI 单位, 米/帕) ----
    _DEFAULTS = {
        "plate_h_l":  0.10,     # 水平板长 100mm
        "plate_h_w":  0.06,     # 水平板宽 60mm
        "plate_h_t":  0.005,    # 水平板厚 5mm
        "plate_v_l":  0.06,     # 竖直板长 60mm
        "plate_v_t":  0.005,    # 竖直板厚 5mm
        "plate_v_h":  0.04,     # 竖直板高 40mm
        "e_mod":      2.1e11,   # 结构钢
        "nu":         0.3,
        "mu":         0.2,      # 钢-钢摩擦系数 (frictional 必需)
        "load_pres":  5.0e6,    # 顶面下压 5 MPa (正数=压力)
        "mesh_size":  0.008,    # 网格 8mm
    }

    # ---- 可优化参数 ----
    # 注意: mu 不建议作为优化变量 (是物理量, 不是设计参数)
    _OPTIMIZABLE = {
        "plate_v_t":  (0.003, 0.015),  # 竖直板厚 3-15mm (影响 bending)
        "plate_v_h":  (0.02,  0.08),   # 竖直板高 20-80mm
        "plate_h_t":  (0.003, 0.015),  # 水平板厚 3-15mm
        "load_pres":  (1.0e6, 3.0e7),  # 载荷 1-30 MPa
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
            "F04_frictional_interface",
            "F07_constrained_edge",
            "F08_thin_plate",
            "F10_mesh_adequacy",
        ]