"""
螺栓预紧装配体问题模板 (阶段 5 - 第六个问题类型)

系统支持的第四个装配体, 也是迄今为止最复杂的装配体:
  - 5 个零件 (上板 + 下板 + 螺栓头 + 螺栓杆 + 螺栓尾)
  - 5 个接触对 (1 个 frictional + 4 个 bonded)
  - 2 个 loadstep (先预紧, 后剪切)
  - 等效压力法模拟螺栓预紧 (替代 PRETS179)

几何: M8 螺栓贯穿上下两块板, 螺栓头压上板顶面, 螺母压下板底面
  载荷: LS1 螺栓预紧 18 kN (等效压力施加在螺栓头顶面)
        LS2 上板 +X 侧面剪切推力 5 MPa
  接触: 板间 frictional 摩擦, 螺栓与板的接触全部 bonded

物理工况意义:
  典型的"螺栓夹紧的双板搭接"工况。预紧力建立板间摩擦,
  外部剪切力试图让板间滑移, 测试摩擦力是否足够。
  默认参数下: 摩擦力 3.6 kN > 推力 3.0 kN, 板间发生少量微滑 (~50um),
  没有大幅滑移。

应力数值说明 (重要):
  采用等效压力法时, 螺栓头顶面的压力集中会让该位置局部应力数值偏高
  (默认参数下达到 700-1400 MPa). 这是数值 artifact, 不是真实螺栓应力.
  本模型的核心结果是"板间夹紧力"和"接触面滑移量", 不应将螺栓杆内
  的应力数值当作真实螺栓应力. 如需精确螺栓应力分析, 应建立含螺栓孔
  的精细模型 + PRETS179 单元.

载荷符号约定:
  preload    > 0 (单位: N)  螺栓预紧力, 等效为螺栓头顶面向下压力
  shear_pres > 0 (单位: Pa) 上板 +X 侧面向 -X 推力
"""
from typing import Dict, Any
from problems.base import ProblemTemplate
from tools.apdl_generator import generate_apdl


class BoltedPlates(ProblemTemplate):
    """螺栓预紧装配 (等效压力法 + frictional 板间 + 双 loadstep)"""

    name = "bolted_plates"
    display_name = "螺栓预紧装配 (双板搭接)"
    description = (
        "由两块矩形板通过一颗 M8 螺栓贯穿夹紧组成的装配体, "
        "演示螺栓装配的两个核心物理: (1) 预紧力如何建立板间夹紧 "
        "(等效压力法模拟, 不用 PRETS179, 故螺栓内部应力是数值上界, "
        "不应当作真实应力解读); (2) 板间 frictional 摩擦如何抵抗外部"
        "剪切推力, 测试是否发生滑移。"
        "默认 18 kN 预紧 + 5 MPa 剪切下板间微滑约 50 um, 摩擦主要顶住。"
        "适用场景: 螺栓搭接、法兰盘连接、栓接结构的应力和防滑分析。"
        "这是系统支持的第四个装配体, 也是迄今最复杂的: 5 个零件 + "
        "5 个接触对 + 双 loadstep。当用户提到 '螺栓'、'预紧'、'M8'、"
        "'螺栓装配'、'夹紧'、'栓接'、'板的螺栓连接' 等时使用。"
    )

    _APDL_TEMPLATE = "bolted_plates"

    # ---- 默认参数 (SI 单位) ----
    _DEFAULTS = {
        # 板几何 (上下板同尺寸)
        "plate_l":          0.10,    # 板长 100mm
        "plate_w":          0.06,    # 板宽 60mm
        "plate_t":          0.01,    # 板厚 10mm (每块)
        # M8 螺栓 (公称直径 8mm, 杆半径 4mm)
        "bolt_r_shaft":     0.004,   # 杆半径 4mm
        "bolt_r_head":      0.006,   # 头/尾半径 6mm (实际 M8 螺栓头约 6.5mm, 取 6mm 圆整)
        "bolt_h_head":      0.005,   # 头/尾厚度 5mm
        # 材料
        "e_mod":            2.1e11,  # 结构钢
        "nu":               0.3,
        "mu":               0.2,     # 钢-钢摩擦系数
        # 载荷
        "preload":          18000.0, # LS1 预紧力 18 kN (M8 8.8 级典型推荐值, 单位 N!)
        "shear_pres":       5.0e6,   # LS2 剪切推力 5 MPa
        # 网格
        "mesh_size_plate":  0.008,   # 板网格 8mm
        "mesh_size_bolt":   0.002,   # 螺栓网格 2mm (圆柱要细)
    }

    # ---- 可优化参数 ----
    # 注意: 几何参数 (plate_t, bolt_r_*) 优化时要保持工程合理性
    # 关键参数是 preload (能直接控制摩擦力, 进而控制是否打滑)
    _OPTIMIZABLE = {
        "preload":          (5000.0,  40000.0),    # 预紧 5-40 kN (关键, 控制夹紧力)
        "shear_pres":       (1.0e6,   2.0e7),      # 剪切 1-20 MPa
        "plate_t":          (0.005,   0.02),       # 板厚 5-20mm
        "bolt_r_shaft":     (0.003,   0.008),      # 杆半径 3-8mm (M6 到 M16 区间)
         "bolt_r_head":      (0.005,   0.014),    # ⭐ 新增: 螺栓头半径 5-14mm (M8 到 M24 范围)
         "bolt_h_head":      (0.004,   0.010),    # ⭐ 螺栓头厚度 4-10mm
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
            "F05_bolted_preload",
            "F07_constrained_edge",
            "F10_mesh_adequacy",
        ]