"""
热-结构耦合矩形板问题模板 (阶段 6 - 第一个多物理场场景)

这是系统支持的第一个多物理场耦合问题, 标志着系统从"纯结构 FEA"
扩展到"耦合场 FEA"。架构改动很小 (10%), 主要变化:
  1. 单元类型从 SOLID185 -> SOLID226 (耦合场单元)
  2. 材料增加 ALPX (热膨胀) 和 KXX (热导率)
  3. 边界条件增加 D,...,TEMP (温度约束)
  4. 单次 SOLVE 同时求解温度场和位移场 (稳态)

几何: 矩形板, 左面固定 + hot 温度, 右面自由 + cold 温度
物理: 温度梯度 -> 热膨胀 -> 受约束端产生热应力

工况意义:
  这是热应力的最简化教学案例。真实工程对应:
  - 焊接残余应力 (焊后冷却, 边缘约束)
  - 高温管道在墙体固定处的热应力
  - 印刷电路板上 CTE 失配 (简化前驱)
"""
from typing import Dict, Any
from problems.base import ProblemTemplate
from tools.apdl_generator import generate_apdl


class PlateThermal(ProblemTemplate):
    """热-结构耦合矩形板 (稳态, SOLID226)"""

    name = "plate_thermal"
    display_name = "热-结构耦合矩形板"
    description = (
        "一块矩形板的稳态热-结构耦合分析: 板的一面设定高温, 另一面"
        "设定低温, 温差通过热传导在板内形成温度梯度; 高温侧因热膨胀"
        "想要伸长, 但板的一端被机械约束(固定), 因此在约束端附近"
        "产生最大热应力。"
        "这是系统支持的第一个多物理场耦合问题, 使用 SOLID226 耦合场"
        "单元, 单次求解同时得到温度场、位移场、应力场。"
        "适用场景: 焊接残余应力初步估算、温差变形分析、约束端热应力"
        "评估、CTE (热膨胀系数) 失配的简化模型。"
        "当用户提到 '热应力'、'温度引起的应力'、'温差变形'、"
        "'热膨胀'、'热-结构耦合'、'thermal stress'、'热载荷'、"
        "'温度场' 等关键词时使用此问题类型。"
    )

    _APDL_TEMPLATE = "plate_thermal"

    # ---- 默认参数 (SI 单位, 温度用 摄氏度) ----
    _DEFAULTS = {
        # 几何
        "plate_l":   0.10,       # 板长 100mm
        "plate_w":   0.06,       # 板宽 60mm
        "plate_t":   0.005,      # 板厚 5mm
        # 力学材料 (结构钢)
        "e_mod":     2.1e11,     # 弹性模量 210 GPa
        "nu":        0.3,        # 泊松比
        # 热学材料 (结构钢)
        "alpha":     12.0e-6,    # 热膨胀系数 12e-6 1/degC
        "k_cond":    50.0,       # 热导率 50 W/m/K
        "rho":       7850.0,     # 密度 (稳态不影响结果, 设标准值)
        "c_spec":    480.0,      # 比热 (稳态不影响, 设标准值)
        # 温度
        "t_ref":     20.0,       # 参考温度 20 degC (无热应变)
        "temp_hot":  100.0,      # 左面 100 degC
        "temp_cold": 20.0,       # 右面 20 degC (= TREF, 无热应变)
        # 网格
        "mesh_size": 0.005,      # 5mm
    }

    # ---- 可优化参数 ----
    # 注意:
    #   1. 温度差是控制热应力的关键参数
    #   2. 几何 (plate_t, plate_l) 也会显著影响
    #   3. 材料属性 (alpha, k_cond) 通常不优化 (是物理常数)
    _OPTIMIZABLE = {
        "temp_hot":  (40.0,   400.0),    # 高温端 40-400 degC
        "temp_cold": (-40.0,   80.0),    # 低温端 -40~80 degC
        "plate_t":   (0.002,  0.020),    # 板厚 2-20mm
        "plate_l":   (0.05,   0.20),     # 板长 50-200mm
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
            "F06_thermal_gradient",
            "F07_constrained_edge",
            "F08_thin_plate",
            "F10_mesh_adequacy",
        ]