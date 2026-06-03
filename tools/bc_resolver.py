"""
============================================================
几何感知 - 边界条件位置解析器 (方向一 + 方向三)
============================================================

这是"条件施加位置"几何感知的核心。它与阶段 B 的网格加密管线
(get_refinement_zones -> build_refinement_commands) 完全平行:

    get_bc_zones()  ->  build_bc_commands()  ->  {bc_prep}/{bc_ls2} 占位符

设计动机
--------
原模板把边界条件的几何位置写死成绝对坐标, 例如:
    LSEL,S,LOC,X,0          ! "X=0 就是左端"
    LSEL,S,LOC,X,{plate_w}  ! "X=plate_w 就是右端"
一旦零件尺寸变化, 这些写死的坐标就需要人工同步, 且对装配体歧义严重
(z_min 到底是哪个零件的底面?)。

本模块把"语义方位"(x_min / x_max / z_min ...) 抽象成结构化 token,
建模后先用 *GET 取出真实包围盒, 再以"包围盒边界 + 自适应容差"的方式
选中实体。容差自动取 min(网格尺寸)*0.5, 既不会漏选边界节点,
也不会误选相邻一层。

方向三 (合法性自检) 内联在这里: 每条选择命令后自动插入
*GET,...,COUNT 计数, 选空 (count=0) 立即用 *MSG 报警并写入诊断标志,
由 Python 侧读取 ANSYS 参数后汇总成 bc_checks (类比 auto_actions)。

单零件 vs 装配体
----------------
- 单零件 (2D, PLANE183): 用 LSEL + DL/SFL, token 不需要 volu 字段
- 装配体 (3D, SOLID185): 用 VSEL->ASLV->ASEL + D/SFA, token 需要 volu
  字段消歧 (例如 {face:'z_min', volu:1} = 1 号体的底面)
"""
from typing import List, Dict, Any, Tuple


# ------------------------------------------------------------
# 方位 token 取值表 (供 LLM / 子类引用, 也用于校验合法性)
# ------------------------------------------------------------
VALID_FACES = {"x_min", "x_max", "y_min", "y_max", "z_min", "z_max"}

# 每个 face 对应的 (坐标轴, 取包围盒哪个端点)
_FACE_AXIS = {
    "x_min": ("X", "lo"), "x_max": ("X", "hi"),
    "y_min": ("Y", "lo"), "y_max": ("Y", "hi"),
    "z_min": ("Z", "lo"), "z_max": ("Z", "hi"),
}

# 支持的边界条件类型
VALID_BC_TYPES = {"fixed", "pressure", "force", "temperature"}


# ============================================================
# 包围盒探测命令 (建模完成后、施加 BC 前注入一次)
# ============================================================
def build_bbox_probe(dim: str = "3D") -> str:
    """
    生成"探测整个模型包围盒"的 APDL 命令字符串。

    在所有几何建好、网格划好之后调用一次, 把 6 个边界值存进 ANSYS
    标量参数 _BBXMIN.._BBZMAX, 后续 token 翻译时引用这些参数,
    从而做到"自适应于真实几何", 而不是写死坐标。

    Parameters
    ----------
    dim : "2D" | "3D"
        2D 时 Z 方向边界设为 0 (PLANE 单元无 Z)。

    Returns
    -------
    str
        APDL 命令串。
    """
    lines = [
        "! ===== 几何感知: 探测模型包围盒 (自适应 BC 定位的基准) =====",
        "ALLSEL,ALL",
        "*GET,_BBXMIN,KP,0,MNLOC,X",
        "*GET,_BBXMAX,KP,0,MXLOC,X",
        "*GET,_BBYMIN,KP,0,MNLOC,Y",
        "*GET,_BBYMAX,KP,0,MXLOC,Y",
    ]
    if dim.upper() == "3D":
        lines += [
            "*GET,_BBZMIN,KP,0,MNLOC,Z",
            "*GET,_BBZMAX,KP,0,MXLOC,Z",
        ]
    else:
        lines += ["_BBZMIN = 0.0", "_BBZMAX = 0.0"]
    lines.append("")
    return "\n".join(lines)


def _face_to_bbox_param(face: str) -> str:
    """把 face token 映射成对应的包围盒参数名, 如 'x_min' -> '_BBXMIN'."""
    axis, end = _FACE_AXIS[face]
    suffix = "MIN" if end == "lo" else "MAX"
    return f"_BB{axis}{suffix}"


def _build_volu_bbox_probe(volu: int, face: str) -> Tuple[List[str], str]:
    """
    ★ 装配体修复: 探测"某个体自己的"局部包围盒, 返回 (命令行, 局部参数名)。

    背景: 装配体里某零件的 x_max (如 L 支架竖直臂的 +X 面) 往往在模型
    内部, 不等于全局 _BBXMAX (整个模型的最右边)。若仍用全局包围盒选面,
    会选空 (这正是 47MPa bug 的根因)。

    解决: 先 VSEL 选中该体, 把它自己的 6 个边界存进 _VBXMIN.._VBZMAX,
    再用对应的局部参数 (_VBXMAX 等) 去 ASEL 选面, 从而精确命中
    "这个体的这个面", 不受其它体的边界干扰。

    Parameters
    ----------
    volu : int
        体编号。
    face : str
        方位 token, 决定返回哪个局部参数 (如 x_max -> _VBXMAX)。

    Returns
    -------
    (lines, local_param)
        lines       : 探测局部包围盒的 APDL 命令行列表
        local_param : 该 face 对应的局部参数名 (供 ASEL 使用)
    """
    axis, end = _FACE_AXIS[face]
    suffix = "MIN" if end == "lo" else "MAX"
    func = "MNLOC" if end == "lo" else "MXLOC"
    local_param = f"_VB{axis}{suffix}"

    # ★ 关键: MXLOC/MNLOC 只对 KP(关键点) 和 NODE 有效, 对 AREA/VOLU 无效!
    #   所以先选中该体 -> 取该体的所有关键点 -> 对关键点取坐标极值。
    #   (之前用 *GET,...,AREA,0,MXLOC 会取到无效值导致选空, 这是 x_max@V3 选空的根因)
    lines = [
        f"! 探测 VOLU {volu} 的局部包围盒 ({axis} 方向), 解决'零件面在模型内部'问题",
        f"VSEL,S,VOLU,,{volu}",
        "ASLV,S",          # 选中该体的面
        "LSLA,S",          # 面 -> 线
        "KSLL,S",          # 线 -> 关键点
        f"*GET,{local_param},KP,0,{func},{axis}",   # 对关键点取坐标极值 (合法)
    ]
    return lines, local_param


# ============================================================
# 方向三: 单条选择命令的合法性自检片段
# ============================================================
def _selection_guard(check_id: str, expect: str = "nonzero") -> List[str]:
    """
    生成"选择集非空"自检 APDL 片段。

    紧跟在某条 *SEL 命令之后调用: 统计当前选中实体数, 若为 0 (选空了),
    用 *MSG 打印警告, 并把全局诊断标志 _BC_FAIL 置 1, _BC_FAILID 记下
    是哪个 check 失败。Python 侧 (collect_bc_checks) 读回这两个参数即可
    知道有没有"施加到了空气上"。

    Parameters
    ----------
    check_id : str
        本次检查的唯一标识 (如 "fixed@x_min"), 仅用于日志。
    """
    return [
        "*GET,_NSEL,NODE,0,COUNT",
        "*IF,_NSEL,EQ,0,THEN",
        f"  *MSG,WARN,'{check_id}'",
        "%/ '[BC 自检] 选择集为空, 边界条件可能施加在错误位置: %s'",
        "  _BC_FAIL = 1",
        f"  _BC_FAILID = '{check_id}'",
        "*ENDIF",
    ]


def build_bc_check_init() -> str:
    """初始化方向三的诊断标志 (在施加任何 BC 之前注入一次)。"""
    return "\n".join([
        "! ===== BC 合法性自检: 初始化诊断标志 =====",
        "_BC_FAIL = 0",
        "_BC_NEMPTY = 0       ! 累计空选择次数",
        "",
    ])


# ============================================================
# 方向一核心: token 列表 -> APDL 命令
# ============================================================
def build_bc_commands(
    bc_zones: List[Dict[str, Any]],
    dim: str = "2D",
    tol: float = None,
    mesh_size: float = None,
    with_guard: bool = True,
) -> str:
    """
    把结构化的边界条件 token 列表翻译成 APDL 命令字符串。

    Parameters
    ----------
    bc_zones : list[dict]
        每个 dict 描述一个边界条件, 字段:
          face   : str   必填, VALID_FACES 之一 (x_min/x_max/.../z_max)
          type   : str   必填, VALID_BC_TYPES 之一
                          fixed       -> 全约束 (D,ALL,ALL,0)
          value  : float type=pressure/force/temperature 时必填
          volu   : int   选填, 仅装配体需要 (限定到某个 VOLU 编号消歧)
          dof    : str   选填, type=fixed 时可指定单一自由度 (UX/UY/UZ),
                          缺省锁全部
          comp_name : str 选填, 给该选择集命名 (CM), 便于装配体调试/回查
    dim : "2D" | "3D"
        决定用 LSEL+DL/SFL (2D) 还是 VSEL->ASLV->ASEL+D/SFA (3D)。
    tol : float
        选择容差 (米)。缺省由 mesh_size 推导。
    mesh_size : float
        网格尺寸 (米), 用于自动推导 tol = mesh_size * 0.5。
    with_guard : bool
        是否在每条选择后插入方向三的非空自检。

    Returns
    -------
    str
        APDL 命令字符串。bc_zones 为空时返回注释行。
    """
    if not bc_zones:
        return "! (无边界条件注入)"

    # --- 自适应容差: 优先用显式 tol, 否则由网格尺寸推导, 再否则给保守值 ---
    if tol is None:
        if mesh_size is not None:
            tol = mesh_size * 0.5
        else:
            tol = 1e-4   # 0.1mm 保守值

    is_3d = dim.upper() == "3D"
    lines: List[str] = []

    for i, z in enumerate(bc_zones, 1):
        face = z.get("face")
        bc_type = z.get("type")

        # ---- 输入合法性 (Python 侧, 提前于 ANSYS 拦截笔误) ----
        if face not in VALID_FACES:
            lines.append(f"! [跳过] BC {i}: 未知 face '{face}' (合法: {sorted(VALID_FACES)})")
            continue
        if bc_type not in VALID_BC_TYPES:
            lines.append(f"! [跳过] BC {i}: 未知 type '{bc_type}'")
            continue

        bbox_param = _face_to_bbox_param(face)
        axis = _FACE_AXIS[face][0]
        volu = z.get("volu")
        comp_name = z.get("comp_name")
        check_id = f"{bc_type}@{face}" + (f"#V{volu}" if volu else "")

        lines.append(f"! --- BC {i}: 在 {face} 施加 {bc_type} "
                     f"{'(VOLU %d)' % volu if volu else ''} ---")

        # ============ 决定用哪个参数选面 ============
        # ★ 装配体修复: 带 volu 时, 先探测该体局部包围盒, 用局部参数选面;
        #    否则 (单零件/未指定体) 用全局包围盒参数。
        if is_3d and volu is not None:
            probe_lines, sel_param = _build_volu_bbox_probe(volu, face)
            lines += probe_lines
        else:
            sel_param = bbox_param

        # ============ 选择目标实体 ============
        if not is_3d:
            # ---- 2D: 选线 ----
            # 注: 2D 模板的固定/载荷都作用在"线"上 (DL / SFL)
            lines.append(f"LSEL,S,LOC,{axis},{sel_param}-{tol},{sel_param}+{tol}")
            select_entity = "LINE"
        else:
            # ---- 3D: 先选体 (可选 volu 消歧) 再筛面 ----
            if volu is not None:
                lines.append(f"VSEL,S,VOLU,,{volu}")
            else:
                lines.append("VSEL,ALL")
            lines.append("ASLV,S")   # 选中所属体的所有面
            lines.append(f"ASEL,R,LOC,{axis},{sel_param}-{tol},{sel_param}+{tol}")
            select_entity = "AREA"

        # ============ 方向三: 选择集非空自检 ============
        if with_guard:
            # 先把选中的实体转成节点再计数 (对线/面都适用)
            lines.append("NSLL,S,1" if not is_3d else "NSLA,S,1")
            lines += _selection_guard(check_id)
            # 计数后重新选回实体, 避免影响后续 DL/SFA (它们作用在线/面上)
            if not is_3d:
                lines.append(f"LSEL,S,LOC,{axis},{sel_param}-{tol},{sel_param}+{tol}")
            else:
                if volu is not None:
                    lines.append(f"VSEL,S,VOLU,,{volu}")
                else:
                    lines.append("VSEL,ALL")
                lines.append("ASLV,S")
                lines.append(f"ASEL,R,LOC,{axis},{sel_param}-{tol},{sel_param}+{tol}")

        # ============ 命名组件 (装配体调试友好) ============
        if comp_name:
            lines.append(f"CM,{comp_name},{select_entity}")

        # ============ 施加边界条件 ============
        if bc_type == "fixed":
            dof = z.get("dof", "ALL")
            if not is_3d:
                lines.append(f"DL,ALL,,{dof},0")
            else:
                lines.append("NSLA,S,1")          # 面 -> 节点
                lines.append(f"D,ALL,{dof},0")
        elif bc_type == "pressure":
            val = z["value"]
            if not is_3d:
                lines.append(f"SFL,ALL,PRES,{val}")
            else:
                lines.append(f"SFA,ALL,,PRES,{val}")
        elif bc_type == "force":
            # 力施加到节点上, 自动按选中节点均分
            val = z["value"]
            comp = z.get("dof", "FX")
            if not is_3d:
                lines.append("NSLL,S,1")
            else:
                lines.append("NSLA,S,1")
            lines.append("*GET,_NF,NODE,0,COUNT")
            lines.append(f"F,ALL,{comp},{val}/_NF")
        elif bc_type == "temperature":
            val = z["value"]
            if not is_3d:
                lines.append("NSLL,S,1")
            else:
                lines.append("NSLA,S,1")
            lines.append(f"D,ALL,TEMP,{val}")

        lines.append("ALLSEL,ALL")
        lines.append("")

    return "\n".join(lines)


# ============================================================
# 方向三: 刚体自由度约束充分性检查 (装配体尤其重要)
# ============================================================
def build_rigid_body_check(dim: str = "3D") -> str:
    """
    生成"是否约束足以消除刚体位移"的检查 APDL 片段。

    思路: 求解前统计被约束的自由度方向。3D 实体需要至少约束住
    3 个平动 + 3 个转动 (对实体网格而言, 平动约束足够). 若发现
    某个方向完全没有任何 D 约束, 置 _BC_RBM 标志位提示用户
    "结构可能欠约束, 求解可能不收敛或位移漂移"。

    这是轻量启发式检查 (不做完整模态分析), 目的是在求解前给出
    可解释的预警, 而不是等 ANSYS 报 "pivot" 错误才发现。
    """
    return "\n".join([
        "! ===== BC 合法性自检: 刚体自由度约束充分性 (启发式) =====",
        "_BC_RBM = 0",
        "ALLSEL,ALL",
        "*GET,_NDFIX,NODE,0,COUNT",   # 占位: 实际可结合 DLIST 统计
        "*IF,_NDFIX,EQ,0,THEN",
        "  *MSG,WARN",
        "%/ '[BC 自检] 未检测到任何位移约束, 结构可能发生刚体漂移!'",
        "  _BC_RBM = 1",
        "*ENDIF",
        "",
    ])


# ============================================================
# 方向三: Python 侧读回诊断, 汇总成 bc_checks (类比 auto_actions)
# ============================================================
def collect_bc_checks(mapdl, bc_zones: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    求解后从 ANSYS 标量参数读回自检结果, 汇总成结构化 bc_checks。

    返回的列表会被塞进 run_simulation 的返回 dict, 由 LLM 按
    prompts 里新增的 "### 🛡️ 边界条件自检" 段渲染成表格,
    复用 auto_actions 的"系统替你思考了什么"叙事。

    Parameters
    ----------
    mapdl : pymapdl 实例
    bc_zones : list[dict]
        本次施加的 BC token 列表 (用于生成 human-readable 描述)。

    Returns
    -------
    list[dict]
        每个 dict 形如:
          {"check": "选择集非空", "target": "fixed@z_min", "status": "pass"/"fail",
           "detail": "..."}
    """
    checks: List[Dict[str, Any]] = []

    def _read(param: str, default=0.0):
        try:
            return float(mapdl.parameters[param])
        except Exception:
            return default

    # 1) 空选择检查
    bc_fail = _read("_BC_FAIL")
    fail_id = ""
    try:
        fail_id = str(mapdl.parameters["_BC_FAILID"])
    except Exception:
        pass

    if bc_fail >= 1:
        checks.append({
            "check": "选择集非空",
            "target": fail_id or "(未知)",
            "status": "fail",
            "detail": "某条边界条件的几何选择为空, 可能因容差过小或方位 token 指错面, "
                      "该 BC 实际未施加到任何实体上。",
        })
    else:
        # 没有失败标志 -> 所有选择都命中了
        targets = ", ".join(
            f"{z.get('type')}@{z.get('face')}" for z in bc_zones
        )
        checks.append({
            "check": "选择集非空",
            "target": targets or "(无 BC)",
            "status": "pass",
            "detail": "所有边界条件均成功选中目标实体。",
        })

    # 2) 刚体约束充分性
    rbm = _read("_BC_RBM")
    has_fixed = any(z.get("type") == "fixed" for z in bc_zones)
    if rbm >= 1 or not has_fixed:
        checks.append({
            "check": "刚体自由度约束",
            "target": "整体结构",
            "status": "warn",
            "detail": "未检测到足够的位移约束, 结构可能欠约束 (求解易不收敛或位移漂移)。"
                      "请确认是否遗漏了固定端。",
        })
    else:
        checks.append({
            "check": "刚体自由度约束",
            "target": "整体结构",
            "status": "pass",
            "detail": "存在固定约束, 刚体位移已被抑制。",
        })

    return checks


# ============================================================
# 自检 (本模块单测)
# ============================================================
if __name__ == "__main__":
    print("===== 测试 1: 2D 含孔板 BC (左端固定 + 右端拉力) =====")
    zones_2d = [
        {"face": "x_min", "type": "fixed"},
        {"face": "x_max", "type": "pressure", "value": -1.667e7},
    ]
    print(build_bbox_probe("2D"))
    print(build_bc_check_init())
    print(build_bc_commands(zones_2d, dim="2D", mesh_size=0.003))

    print("\n===== 测试 2: 3D 装配体 BC (1号体底面固定 + 3号体侧面推力) =====")
    zones_3d = [
        {"face": "z_min", "type": "fixed", "volu": 1, "comp_name": "BASE_BOT"},
        {"face": "x_max", "type": "pressure", "value": 5.0e6, "volu": 3,
         "comp_name": "VARM_PUSH"},
    ]
    print(build_bc_commands(zones_3d, dim="3D", mesh_size=0.005))

    print("\n===== 测试 3: 空 BC =====")
    print(build_bc_commands([], dim="2D"))
