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