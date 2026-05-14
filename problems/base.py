"""
问题模板抽象基类 (架构重构 - 地基)

每一种可仿真的工程问题(含孔平板、L型支架、阶梯轴...)
都实现为一个 ProblemTemplate 子类。

设计目标:
  - agent 从"含孔板求解器"升级为"通用 FEA 调度器"
  - 新增问题类型 = 新增一个子类 + 注册一行, 不动主循环
"""
from abc import ABC, abstractmethod
from typing import Dict, Any


class ProblemTemplate(ABC):
    """所有问题模板的抽象基类"""

    # ---- 子类必须以类属性形式提供以下元信息 ----
    name: str = ""           # 唯一标识, 如 "plate_with_hole"
    display_name: str = ""   # 人类可读名, 如 "含孔平板"
    description: str = ""    # 给 LLM 看的说明: 什么场景该用这个模板

    @abstractmethod
    def generate_apdl(self, params: Dict[str, Any]) -> str:
        """
        根据参数生成完整 APDL 脚本字符串。
        通常内部调用 tools.apdl_generator.generate_apdl 填模板。
        """
        ...

    @abstractmethod
    def default_params(self) -> Dict[str, Any]:
        """返回这个模板的默认参数字典(用户没指定时用)"""
        ...

    @abstractmethod
    def optimizable_params(self) -> Dict[str, tuple]:
        """
        返回可被 iterate_optimize 优化的参数及其范围。
        格式: {"参数名": (下限, 上限), ...}  (SI 单位)
        """
        ...

    def merge_params(self, user_params: Dict[str, Any]) -> Dict[str, Any]:
        """把用户给的参数和默认参数合并 (用户优先)"""
        return {**self.default_params(), **(user_params or {})}

    def param_info(self) -> Dict[str, Any]:
        """返回这个模板的完整元信息 (供 LLM / UI 展示)"""
        return {
            "name": self.name,
            "display_name": self.display_name,
            "description": self.description,
            "default_params": self.default_params(),
            "optimizable_params": {
                k: list(v) for k, v in self.optimizable_params().items()
            },
        }
