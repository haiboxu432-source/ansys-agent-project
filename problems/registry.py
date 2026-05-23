"""
问题模板注册表 (架构重构 - 核心)

所有问题模板在这里集中注册。
agent 通过这个注册表查询"有哪些问题类型可选"、"某类型怎么求解"。

新增一个问题类型的步骤:
  1. 在 problems/ 下写一个新的 XxxTemplate 类
  2. 在这里 import 并加入 _REGISTRY 字典
  3. 完成 —— 不需要改 agent_loop.py 或任何主循环代码
"""
from typing import Dict, List, Optional
from problems.base import ProblemTemplate
from problems.plate_with_hole import PlateWithHole
from problems.l_bracket import LBracket   # ⭐ Day 3 新增
from problems.stacked_plates import StackedPlates   # ⭐ 阶段2新增
from problems.t_plates import TPlates   # ⭐ 阶段4 新增 (frictional 接触)
from problems.l_bracket_on_base import LBracketOnBase  # ⭐ 阶段4 新增 (frictional + 双 loadstep)
from problems.bolted_plates import BoltedPlates    # ⭐ 阶段5 新增 (螺栓预紧)
from problems.plate_thermal import PlateThermal   # 阶段6 新增 (多物理场!)

# ============================================================
# 注册表: 所有可用的问题模板
# ============================================================
_REGISTRY: Dict[str, ProblemTemplate] = {
    "plate_with_hole": PlateWithHole(),
    "l_bracket": LBracket(),   # ⭐ Day 3 新增
    "stacked_plates": StackedPlates(),   # ⭐ 阶段2新增
    "t_plates": TPlates(),   # ⭐ 阶段4 新增 (frictional 接触)
    "l_bracket_on_base": LBracketOnBase(),         # ⭐ 阶段4 新增
    "bolted_plates":     BoltedPlates(),           # ⭐ 阶段5 新增
    "plate_thermal":      PlateThermal(),         # 阶段6 新增
}

# 默认问题类型 (用户没明确指定时用这个, 保持向后兼容)
DEFAULT_PROBLEM = "plate_with_hole"


def get_template(name: str) -> Optional[ProblemTemplate]:
    """按名字取问题模板, 不存在返回 None"""
    return _REGISTRY.get(name)


def get_template_or_default(name: str = None) -> ProblemTemplate:
    """取模板, 取不到就回退到默认 (保证 agent 永远有得用)"""
    if name and name in _REGISTRY:
        return _REGISTRY[name]
    return _REGISTRY[DEFAULT_PROBLEM]


def list_templates() -> List[Dict]:
    """
    列出所有问题模板的元信息, 供 LLM 选择 / UI 展示。
    返回: [{"name":..., "display_name":..., "description":...}, ...]
    """
    return [
        {
            "name": t.name,
            "display_name": t.display_name,
            "description": t.description,
        }
        for t in _REGISTRY.values()
    ]


def template_names() -> List[str]:
    """返回所有已注册的模板名列表"""
    return list(_REGISTRY.keys())
