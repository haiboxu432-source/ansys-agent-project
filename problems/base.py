"""
问题模板抽象基类 (架构重构 - 地基)  ★ 已扩展几何感知 BC 接口

每一种可仿真的工程问题(含孔平板、L型支架、阶梯轴...)
都实现为一个 ProblemTemplate 子类。

设计目标:
  - agent 从"含孔板求解器"升级为"通用 FEA 调度器"
  - 新增问题类型 = 新增一个子类 + 注册一行, 不动主循环

★ 几何感知扩展 (方向一):
  在原有 get_refinement_zones (网格加密) 的平行位置, 新增
  get_bc_zones (边界条件位置)。两者结构完全对称:
    get_refinement_zones -> build_refinement_commands -> {refinement_commands}
    get_bc_zones         -> build_bc_commands         -> {bc_prep}/{bc_ls2}
  子类不实现 get_bc_zones 时, 默认返回 None, 表示"该模板仍用模板里
  写死的 BC"(完全向后兼容, 渐进式迁移)。
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional


class ProblemTemplate(ABC):
    """所有问题模板的抽象基类"""

    # ---- 子类必须以类属性形式提供以下元信息 ----
    name: str = ""           # 唯一标识, 如 "plate_with_hole"
    display_name: str = ""   # 人类可读名, 如 "含孔平板"
    description: str = ""    # 给 LLM 看的说明: 什么场景该用这个模板

    # ★ 几何感知: 该模板的空间维度 ("2D" | "3D"), 决定 BC 用线选还是面选
    bc_dim: str = "3D"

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
            "available_faces": self.available_faces(),   # ★ 新增
        }

    # ========================================================
    # ★ 几何感知扩展: 边界条件位置 (方向一)
    # ========================================================
    def available_faces(self) -> Dict[str, str]:
        """
        声明本模板"可施加边界条件的语义面"及其物理含义。

        返回 {face_token: 人类可读说明}, 供 LLM 选择从哪个面施加,
        以及 UI 展示。子类按需覆盖; 默认空字典表示"未声明可用面"
        (LLM 此时应保守, 不主动改 BC 位置)。

        例 (含孔板):
          {"x_min": "左端 (默认固定端)", "x_max": "右端 (默认受拉端)"}
        """
        return {}

    def get_bc_zones(self, params: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
        """
        ★ 方向一核心: 返回本次仿真的边界条件 token 列表。

        返回 None  -> 该模板尚未迁移到结构化 BC, 仍用模板里写死的 BC
                      (build_bc_commands 不会被调用, 完全向后兼容)。
        返回 []    -> 显式表示"无 BC" (一般不用)。
        返回 list  -> 每个元素是一个 BC token, 字段见 bc_resolver.build_bc_commands。

        子类覆盖此方法即完成"BC 位置可被几何感知"。可基于 params 里
        用户指定的方位 (如 fix_face / load_face) 动态生成。
        """
        return None

    def get_bc_zones_split(self, params: Dict[str, Any]) -> Optional[Dict[str, List]]:
        """
        ★ 装配体专用: 把 BC 按求解阶段拆成 prep / ls2 两组。

        装配体 (如 l_bracket_on_base) 的载荷分属不同 loadstep:
          prep : 在 /PREP7 阶段施加的约束 + loadstep1 载荷
          ls2  : 在 /SOL 阶段、第二个 SOLVE 之前施加的 loadstep2 载荷
        对应模板里的 {bc_prep} 和 {bc_ls2} 两个占位符。

        返回 None -> 不拆分 (单零件用 get_bc_zones 即可)。
        返回 {"prep": [...], "ls2": [...]} -> 分两段注入。
        """
        return None
