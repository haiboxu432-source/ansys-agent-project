"""
L 型支架问题模板 (真 3D 版 - SOLID185 实体单元)

与 2D 版的区别:
  - 使用 l_bracket_3d.apdl 模板 (SOLID185)
  - 新增 depth 参数 (Z 方向真实厚度), 替代 2D 版的 thickness 实常数
  - 其余接口完全不变, 注册表/优化器/UI 都不用改

几何: L 形实体 = 竖直臂 + 水平臂, 沿 Z 方向有真实厚度
  固定端 = 竖直臂顶面
  受力端 = 水平臂右端面
  应力集中点 = L 形内拐角
"""
from typing import Dict, Any
from problems.base import ProblemTemplate
from tools.apdl_generator import generate_apdl


class LBracket(ProblemTemplate):
    """L 型支架 (真 3D 实体), 一端固定一端受力"""

    name = "l_bracket"
    display_name = "L型支架"
    description = (
        "L 形的支架零件 (真三维实体模型), 由竖直臂和水平臂组成。"
        "竖直臂顶部固定, 水平臂右端受力。"
        "适用场景: 支架、托架、角铁类零件的三维应力分析。"
        "应力集中通常出现在 L 形的内拐角处。"
        "当用户提到 'L型'、'支架'、'托架'、'角铁'、'拐角零件' 等时使用这个模板。"
    )

    # ⭐ 用 3D 模板 (与 2D 版的 "l_bracket" 区分)
    _APDL_TEMPLATE = "l_bracket_3d"

    # ---- 默认参数 (SI 单位, 米/帕) ----
    _DEFAULTS = {
        "arm_v_h":   0.10,    # 竖直臂高 100mm
        "arm_v_w":   0.02,    # 竖直臂宽 20mm
        "arm_h_l":   0.08,    # 水平臂长 80mm
        "arm_h_w":   0.02,    # 水平臂高 20mm
        "depth":     0.02,    # ⭐ Z 方向厚度 20mm (3D 新增, 替代 2D 的 thickness)
        "e_mod":     2.1e11,  # 结构钢
        "nu":        0.3,
        "load_pres": -1.0e7,  # 受力端压力
        "mesh_size": 0.004,   # ⭐ 3D 网格比 2D 粗一些 (3D 自由度多, 太细会慢/易失败)
    }

    # ---- 可优化参数及范围 (SI 单位) ----
    _OPTIMIZABLE = {
        "arm_v_w":   (0.010, 0.040),   # 竖直臂宽 10-40mm
        "arm_h_w":   (0.010, 0.040),   # 水平臂高 10-40mm
        "depth":     (0.010, 0.040),   # ⭐ 3D 厚度也可优化
        "load_pres": (-3.0e7, -2.0e6), # 载荷范围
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
            "F07_constrained_edge",
            "F09_cantilever_bending",
            "F10_mesh_adequacy",
        ]
    
    def get_refinement_zones(self, params: dict) -> list:
        """阶段 B: L 支架拐角加密.
        
        几何 (l_bracket.apdl):
          RECTNG, 0, arm_v_w, 0, arm_v_h    竖直臂
          RECTNG, 0, arm_h_l, 0, arm_h_w    水平臂
          AADD, ALL                          L 形
        内侧拐角实际位置 = (arm_v_w, arm_h_w)
        """
        if params.get("_no_refine"):
            return []
        
        # 内侧拐角坐标 (修正版)
        corner_x = params["arm_v_w"]   # ⭐ 不是 arm_h_l!
        corner_y = params["arm_h_w"]
        
        local_radius = min(params["arm_v_w"], params["arm_h_w"]) * 0.8
        local_size = params.get("mesh_size", 0.005) / 4.0
        
        return [{
            "type": "corner",
            "center": (corner_x, corner_y),
            "radius": local_radius,
            "local_size": local_size,
        }]