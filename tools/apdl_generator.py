"""
APDL 模板填空工具
"""
from pathlib import Path

# 模板目录(相对项目根目录)
TEMPLATE_DIR = Path(__file__).parent.parent / "apdl_templates"


def generate_apdl(template_name: str, params: dict) -> str:
    """
    根据模板名和参数,生成完整的 APDL 脚本字符串
    
    Parameters
    ----------
    template_name : str
        模板文件名(不含 .apdl 扩展名), 例如 "plate_with_hole"
    params : dict
        参数字典, 键名必须与模板中的 {占位符} 匹配
    
    Returns
    -------
    str
        填充完毕的 APDL 脚本字符串
    
    Raises
    ------
    FileNotFoundError
        模板文件不存在
    KeyError
        params 缺少模板需要的参数
    
    Examples
    --------
    >>> apdl = generate_apdl("plate_with_hole", {
    ...     "plate_w": 0.1, "plate_h": 0.06, "plate_t": 0.005,
    ...     "hole_r": 0.005, "hole_x": 0.05, "hole_y": 0.03,
    ...     "e_mod": 2.1e11, "nu": 0.3,
    ...     "load_pres": -1.667e7, "mesh_size": 0.003,
    ... })
    """
    template_path = TEMPLATE_DIR / f"{template_name}.apdl"
    
    if not template_path.exists():
        raise FileNotFoundError(
            f"模板文件不存在: {template_path}"
        )
    
    template = template_path.read_text(encoding="utf-8")
    
    # ⭐ 阶段B 兼容性补丁: 任何调用方没传 refinement_commands 时, 自动补默认空注释
    params = dict(params)  # 不修改原字典
    params.setdefault("refinement_commands", "! (无局部加密)")

    # ★ 几何感知 BC 兼容补丁 (方向一): 模板若含 {bc_*} 占位符但调用方没传,
    #   自动补"沿用模板写死 BC"的空注释, 保证未迁移的旧模板/调用零改动可跑。
    #   - {bc_commands} : 单零件单段 BC
    #   - {bc_prep}     : 装配体 prep7 阶段 BC (约束 + loadstep1)
    #   - {bc_ls2}      : 装配体 loadstep2 阶段 BC
    #   - {bbox_probe}  : 包围盒探测 + BC 自检初始化
    params.setdefault("bbox_probe", "! (未启用几何感知 BC 定位)")
    params.setdefault("bc_commands", "! (沿用模板内置 BC)")
    params.setdefault("bc_prep", "! (沿用模板内置 BC: prep 阶段)")
    params.setdefault("bc_ls2", "! (沿用模板内置 BC: loadstep2 阶段)")

    try:
        apdl_script = template.format(**params)
    except KeyError as e:
        raise KeyError(f"参数字典缺少键: {e}")
    
    return apdl_script


# ----------- 单元测试 -----------
if __name__ == "__main__":
    # 测试基线参数
    params = {
        "plate_w": 0.1, "plate_h": 0.06, "plate_t": 0.005,
        "hole_r": 0.005, "hole_x": 0.05, "hole_y": 0.03,
        "e_mod": 2.1e11, "nu": 0.3,
        "load_pres": -1.667e7, "mesh_size": 0.003,
    }
    
    script = generate_apdl("plate_with_hole", params)
    print("生成的 APDL 脚本(前 500 字符):")
    print("-" * 50)
    print(script[:500])
    print("-" * 50)
    print(f"\n总长度: {len(script)} 字符")
    print(f"行数: {len(script.splitlines())}")

# ============================================================
# 阶段 B: 局部网格加密命令生成器
# ============================================================

def build_refinement_commands(zones: list) -> str:
    """
    根据加密区列表生成 APDL 命令字符串.
    
    Parameters
    ----------
    zones : list[dict]
        加密区列表, 每个 dict 形如:
        {
            "type": "hole",           # "hole" | "corner" | ...
            "center": (x, y),         # 对 hole 必填
            "radius": r,              # 对 hole 必填
            "ratio": 3.0,             # 加密区域 = radius × ratio (默认 3)
        }
    
    Returns
    -------
    str
        APDL 命令字符串. 若 zones 为空, 返回注释行 "! (无局部加密)"
    
    Examples
    --------
    >>> build_refinement_commands([])
    '! (无局部加密)'
    
    >>> zones = [{"type": "hole", "center": (0.05, 0.03), "radius": 0.005}]
    >>> print(build_refinement_commands(zones))
    ! --- 加密区 1: hole around (0.05, 0.03), r=0.005 ---
    KSEL, S, LOC, X, 0.04999, 0.05001
    ...
    """
    if not zones:
        return "! (无局部加密)"
    
    lines = []
    for i, zone in enumerate(zones, 1):
        ztype = zone.get("type", "unknown")
        
        if ztype == "hole":
            x, y = zone["center"]
            r = zone["radius"]
            ratio = zone.get("ratio", 3.0)
            target_size = r / ratio   # 加密目标尺寸 (= hole_r / 3)
            tol = r * 0.1             # 选择容差 10%
            
            lines.append(f"! --- 加密区 {i}: hole around ({x}, {y}), r={r} ---")
            # 选中孔的所有弧线 (它们的所有点都在孔的外接矩形内)
            lines.append(f"LSEL, S, LOC, X, {x - r - tol}, {x + r + tol}")
            lines.append(f"LSEL, R, LOC, Y, {y - r - tol}, {y + r + tol}")
            # 设置这些线上的网格尺寸 (覆盖全局 ESIZE)
            lines.append(f"LESIZE, ALL, {target_size}")
            lines.append("ALLSEL, ALL")
            lines.append("")
        
        elif ztype == "corner":
            # ---- L/T 形拐角加密 (用 KSEL + LSLK, 比 LSEL by LOC 更精确) ----
            x = zone["center"][0]
            second_coord = zone["center"][1]
            axes = zone.get("axes", ["X", "Y"])    # 2D 默认 XY, 3D 传 XZ
            local_size = zone["local_size"]
            tol = 1e-5                              # 精确定位关键点的容差
            
            lines.append(f"! --- 加密区 {i}: corner at {zone['center']}, axes={axes} ---")
            # 第一步: 精确定位拐角关键点
            lines.append(f"KSEL, S, LOC, {axes[0]}, {x - tol}, {x + tol}")
            lines.append(f"KSEL, R, LOC, {axes[1]}, {second_coord - tol}, {second_coord + tol}")
            # 第二步: 选中与拐角关键点相连的所有线 (LSKEY=0 = 至少一个端点匹配)
            lines.append("LSLK, S, 0")
            # 第三步: 给这些线设网格尺寸
            lines.append(f"LESIZE, ALL, {local_size}")
            lines.append("ALLSEL, ALL")
            lines.append("")

        else:
            lines.append(f"! --- 跳过未知类型加密区: {ztype} ---")
    
    return "\n".join(lines)


# ============================================================
# 自检
# ============================================================

if __name__ == "__main__":
    # 测试 1: 空 zones
    print("测试 1: 空 zones")
    print(build_refinement_commands([]))
    print()
    
    # 测试 2: 一个孔加密
    print("测试 2: 一个孔加密")
    zones = [{
        "type": "hole",
        "center": (0.05, 0.03),
        "radius": 0.005,
        "ratio": 3.0,
    }]
    print(build_refinement_commands(zones))