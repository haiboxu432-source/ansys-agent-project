"""
含孔平板问题模板 (架构重构)

这是把 Day 1-7 已经验证过的含孔平板逻辑"无损包装"进新架构。
注意: 不重写任何求解逻辑, 只是把散落的默认参数、APDL 生成
集中到一个类里。apdl_templates/plate_with_hole.apdl 模板文件不动。
"""
from typing import Dict, Any
from problems.base import ProblemTemplate
from tools.apdl_generator import generate_apdl


class PlateWithHole(ProblemTemplate):
    """含圆孔的矩形平板, 单轴拉伸"""

    name = "plate_with_hole"
    display_name = "含孔平板"
    description = (
        "矩形薄平板, 中间有一个圆孔, 一端固定一端受拉。"
        "适用场景: 应力集中分析、孔边强度校核、平板类零件。"
        "这是最基础的问题类型, 当用户描述'板'、'平板'、'带孔的板'时使用。"
    )

    # ---- 默认参数 (与原 agent_loop.py 的 DEFAULT_PARAMS 完全一致) ----
    _DEFAULTS = {
        "plate_w": 0.1, "plate_h": 0.06, "plate_t": 0.005,
        "hole_r": 0.005, "hole_x": 0.05, "hole_y": 0.03,
        "e_mod": 2.1e11, "nu": 0.3,
        "load_pres": -1.667e7, "mesh_size": 0.003,
    }

    # ---- 可优化参数及范围 (与 tools/optimizer.py 的 DEFAULT_PARAM_RANGES 一致) ----
    _OPTIMIZABLE = {
        "hole_r":    (0.002,  0.015),
        "hole_x":    (0.015,  0.085),
        "hole_y":    (0.012,  0.048),
        "load_pres": (-3.0e7, -5.0e6),
    }

    def generate_apdl(self, params: Dict[str, Any]) -> str:
        # 复用现有的模板填空器, 模板文件名就是 self.name
        return generate_apdl(self.name, params)

    def default_params(self) -> Dict[str, Any]:
        return dict(self._DEFAULTS)

    def optimizable_params(self) -> Dict[str, tuple]:
        return dict(self._OPTIMIZABLE)

    def detect_features(self, params: dict, result: dict = None) -> list:
        """
        阶段 A: 返回本次仿真涉及的特征 ID 列表.
        
        简化实现: 静态返回. 后续阶段可基于 params/result 动态判断.
        """
        return [
            "F01_hole_stress_concentration",
            "F07_constrained_edge",
            "F08_thin_plate",
            "F10_mesh_adequacy",
        ]

    def get_refinement_zones(self, params: dict) -> list:
        """阶段 B: 根据特征返回需要加密的区域列表."""
        # 临时开关: 用户传 _no_refine=True 时关闭加密 (用于对照实验)
        if params.get("_no_refine"):
            return []
        return [{
            "type": "hole",
            "center": (params["hole_x"], params["hole_y"]),
            "radius": params["hole_r"],
            "ratio": 3.0,
        }]