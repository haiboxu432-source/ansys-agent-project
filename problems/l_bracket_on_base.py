"""
L 支架 + 底板装配体问题模板 (阶段 2 - 第五个问题类型)

系统支持的第三个装配体, 第二个使用 frictional 接触的装配体。
首次引入: 双 loadstep 求解 + 双接触对 (frictional + bonded 混合)。

几何: L 支架坐在底板上, 受预压(夹紧)和水平推力
  V1 底板, 底面固定
  V2 L 支架水平臂, 底面与底板顶面 frictional 接触
  V3 L 支架竖直臂, 底面与水平臂顶面 bonded 接触 (L 内部"焊缝")

载荷工况 (双 loadstep):
  LS1: 在水平臂顶面加预压 clamp_pres (建立法向力 → 激活摩擦)
  LS2: 保持预压 + 在竖直臂 +X 面加水平推力 load_pres

物理意义:
  典型的"螺栓夹紧 L 支架受到横向力"工况。预压不够时 L 支架会沿底板
  滑移; 预压足够时摩擦顶住, 但 L 支架本身会发生悬臂梁弯曲。
  默认参数下竖直臂根部应力会达到 ~360 MPa, 超过结构钢屈服强度,
  这是 frictional 接触正确工作的证据 (要不然滑移会掩盖弯曲应力)。
"""
from typing import Dict, Any
from problems.base import ProblemTemplate
from tools.apdl_generator import generate_apdl


class LBracketOnBase(ProblemTemplate):
    """L 支架 + 底板装配体 (frictional 接触, 双 loadstep)"""

    name = "l_bracket_on_base"
    display_name = "L 支架 + 底板装配"
    description = (
        "由一块底板和一个 L 形支架组成的装配体, L 支架靠预压力(模拟"
        "螺栓夹紧或重物压住)坐在底板上, 接触面是 frictional 摩擦接触"
        "(μ=0.2, 钢-钢典型值)。然后在 L 支架的竖直臂侧面施加水平推力,"
        "测试摩擦力是否足以阻止 L 支架沿底板滑移, 以及 L 支架自身的"
        "弯曲应力。这是双 loadstep 求解(先夹紧后推), 也是首个混合"
        "接触类型(frictional + bonded)的装配体。"
        "适用场景: 螺栓夹紧的支架、压紧装配的工装、机座固定的应力分析。"
        "当用户提到 'L 支架'、'L 型支架装配'、'支架在底板上'、'夹紧'、"
        "'推力'、'摩擦' 等时使用。"
    )

    _APDL_TEMPLATE = "l_bracket_on_base"

    # ---- 默认参数 (SI 单位, 米/帕) ----
    _DEFAULTS = {
        # L 支架几何
        "arm_v_h":       0.10,    # 竖直臂高 100mm
        "arm_v_w":       0.02,    # 竖直臂宽 20mm
        "arm_h_l":       0.08,    # 水平臂长 80mm
        "arm_h_w":       0.02,    # 水平臂高 20mm
        "bracket_depth": 0.02,    # L 支架 Y 厚度 20mm
        # 底板几何
        "base_l":        0.15,    # 底板长 150mm
        "base_w":        0.06,    # 底板宽 60mm
        "base_t":        0.01,    # 底板厚 10mm
        # 材料
        "e_mod":         2.1e11,  # 结构钢
        "nu":            0.3,
        "mu":            0.2,     # 钢-钢摩擦系数
        # 载荷 (双 loadstep)
        "clamp_pres":    40.0e6,  # LS1 预压 40 MPa
        "load_pres":      5.0e6,  # LS2 水平推力 5 MPa
        # 网格
        "mesh_size":     0.005,   # 网格 5mm (L 支架几何细)
    }

    # ---- 可优化参数 ----
    # 默认设计在 5 MPa 推力下 L 根部应力 ~360 MPa, 超过钢屈服 235 MPa
    # 优化方向: 加大竖直臂截面 / 加大水平臂截面 / 降推力 / 加预压
    _OPTIMIZABLE = {
        "arm_v_w":      (0.015, 0.04),    # 竖直臂宽 15-40mm (影响 W, 关键)
        "arm_h_w":      (0.015, 0.04),    # 水平臂高 15-40mm
        "bracket_depth":(0.015, 0.04),    # L 支架厚度 15-40mm
        "clamp_pres":   (1.0e7, 8.0e7),   # 预压 10-80 MPa (用户可调)
        "load_pres":    (1.0e6, 1.0e7),   # 推力 1-10 MPa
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
            "F02_geometric_corner",
            "F04_frictional_interface",
            "F07_constrained_edge",
            "F09_cantilever_bending",
            "F10_mesh_adequacy",
        ]
    
    def get_refinement_zones(self, params: dict) -> list:
        """阶段 B: L 支架 + 底板的拐角加密 (3D).
        
        几何 (l_bracket_on_base.apdl):
          V2 水平臂: 顶面 Z = base_t + arm_h_w
          V3 竖直臂: 左侧 X = (base_l+arm_h_l)/2 - arm_v_w
        L 内侧拐角是一条沿 Y 方向的线, 关键坐标在 X 和 Z.
        """
        if params.get("_no_refine"):
            return []
        
        # 3D 拐角的 X 和 Z 坐标
        corner_x = (params["base_l"] + params["arm_h_l"]) / 2.0 - params["arm_v_w"]
        corner_z = params["base_t"] + params["arm_h_w"]
        
        local_radius = min(params["arm_v_w"], params["arm_h_w"]) * 0.8
        local_size = params.get("mesh_size", 0.005) / 4.0
        
        return [{
            "type": "corner",
            "center": (corner_x, corner_z),   # 注意第二个是 Z 不是 Y!
            "axes": ["X", "Z"],                # 关键: 告诉生成器用 XZ
            "radius": local_radius,
            "local_size": local_size,
        }]
    
    def get_refinement_zones(self, params: dict) -> list:
        """
        阶段 B: L 支架 + 底板的拐角加密 (3D, 3 个独立 BLOCK).
        
        几何关键 (l_bracket_on_base.apdl):
          V2 水平臂: X∈[(base_l-arm_h_l)/2, (base_l+arm_h_l)/2]
                    Z∈[base_t, base_t+arm_h_w]
          V3 竖直臂: X∈[(base_l+arm_h_l)/2-arm_v_w, (base_l+arm_h_l)/2]
                    Z∈[base_t+arm_h_w, base_t+arm_h_w+arm_v_h]
        L 内侧拐角是一条沿 Y 方向的边, 关键坐标:
          X = (base_l+arm_h_l)/2 - arm_v_w
          Z = base_t + arm_h_w
        """
        if params.get("_no_refine"):
            return []
        
        # 3D 拐角坐标 (X, Z)
        corner_x = (params["base_l"] + params["arm_h_l"]) / 2.0 - params["arm_v_w"]
        corner_z = params["base_t"] + params["arm_h_w"]
        
        # 加密邻域 = 0.8 × min(臂宽, 臂高)
        local_radius = min(params["arm_v_w"], params["arm_h_w"]) * 0.8
        
        # 目标尺寸 = 全局 mesh / 4 (跟 l_bracket 一致)
        local_size = params.get("mesh_size", 0.005) / 4.0
        
        return [{
            "type": "corner",
            "center": (corner_x, corner_z),   # 注意是 X 和 Z, 不是 X 和 Y!
            "axes": ["X", "Z"],                # ⭐ 关键
            "radius": local_radius,
            "local_size": local_size,
        }]