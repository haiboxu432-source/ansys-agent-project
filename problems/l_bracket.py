"""
L 型支架问题模板 (Day 3 - 第一个新增问题类型)

2D 平面应力, 风格完全对齐 PlateWithHole:
  - 同样用 PLANE183 + 厚度实常数
  - 同样复用 tools.apdl_generator.generate_apdl 填模板
  - 同样的 result_parser / visualizer 不需要改

几何: L 形 = 竖直臂 + 水平臂
  固定端 = 竖直臂顶部
  受力端 = 水平臂右端
  应力集中点 = L 形内拐角 (与含孔板的"孔边"形成对比)
"""
from typing import Dict, Any
from problems.base import ProblemTemplate
from tools.apdl_generator import generate_apdl


class LBracket(ProblemTemplate):
    """L 型支架, 一端固定一端受力"""

    name = "l_bracket"
    display_name = "L型支架"
    description = (
        "L 形的支架零件, 由竖直臂和水平臂组成。"
        "竖直臂顶部固定, 水平臂右端受力。"
        "适用场景: 支架、托架、角铁类零件的应力分析。"
        "应力集中通常出现在 L 形的内拐角处。"
        "当用户提到 'L型'、'支架'、'托架'、'角铁'、'拐角零件' 等时使用这个模板。"
    )

    # ---- 默认参数 (SI 单位, 米/帕) ----
    # 一个典型的中等尺寸 L 支架
    _DEFAULTS = {
        "arm_v_h":   0.10,    # 竖直臂高 100mm
        "arm_v_w":   0.02,    # 竖直臂宽 20mm
        "arm_h_l":   0.08,    # 水平臂长 80mm
        "arm_h_w":   0.02,    # 水平臂高 20mm
        "thickness": 0.005,   # 板厚 5mm
        "e_mod":     2.1e11,  # 结构钢
        "nu":        0.3,
        "load_pres": -1.0e7,  # 水平臂右端压力 (负=拉力方向)
        "mesh_size": 0.002,   # 网格 2mm (比含孔板细, L 拐角需要)
    }

    # ---- 可优化参数及范围 (SI 单位) ----
    # 优化重点: 通过加厚臂宽/板厚来降低拐角应力
    _OPTIMIZABLE = {
        "arm_v_w":   (0.010, 0.040),   # 竖直臂宽 10-40mm
        "arm_h_w":   (0.010, 0.040),   # 水平臂高 10-40mm
        "thickness": (0.003, 0.015),   # 板厚 3-15mm
        "load_pres": (-3.0e7, -2.0e6), # 载荷范围
    }

    def generate_apdl(self, params: Dict[str, Any]) -> str:
        return generate_apdl(self.name, params)

    def default_params(self) -> Dict[str, Any]:
        return dict(self._DEFAULTS)

    def optimizable_params(self) -> Dict[str, tuple]:
        return dict(self._OPTIMIZABLE)
