"""
可视化工具(PyVista 直接出图版本)

v2 - 阶段3 装配体适配:
  剔除 TARGE170/CONTA174 接触单元, 只用 SOLID 单元的网格出图,
  避免节点数与应力数据数不一致。
"""
import datetime
from pathlib import Path


OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)


def _make_filename(prefix: str, ext: str = "png") -> Path:
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return OUTPUT_DIR / f"{prefix}_{timestamp}.{ext}"


def _get_solid_grid(mapdl):
    """
    ⭐ 阶段3新增: 取"只含实体单元"的网格, 剔除接触单元 (TARGE170/CONTA174)

    装配体场景下, mesh.grid 包含 SOLID + 接触面单元, 但
    post_processing.nodal_eqv_stress 只返回 SOLID 节点的应力,
    两者数量不一致会导致 PyVista 渲染失败。

    此函数通过 ESEL,S,ENAME,,SOLID 选只取实体单元的网格。
    对于单零件场景 (无接触单元), 行为与 mapdl.mesh.grid 完全一致。
    """
    # 选所有实体单元 (185/186/187 都是 SOLIDxxx)
    mapdl.run("/PREP7")
    mapdl.allsel("ALL")
    # ESEL,S,ENAME,,185  只选 SOLID185
    # 但为了通用, 用 ESEL,S,TYPE 也行 - 这里用 ENAME 更稳健
    mapdl.esel("S", "ENAME", "", 185)
    mapdl.esel("A", "ENAME", "", 186)
    mapdl.esel("A", "ENAME", "", 187)
    mapdl.nsle("S")   # 选这些单元的节点
    
    # 取这个选择集对应的网格
    grid = mapdl.mesh.grid.copy()
    
    mapdl.allsel("ALL")  # 恢复全选, 避免影响后续操作
    return grid


def save_stress_plot(mapdl, filename: str = None) -> dict:
    """保存 von Mises 应力云图到 PNG"""
    try:
        if filename:
            output_path = OUTPUT_DIR / filename
        else:
            output_path = _make_filename("stress_plot")
        
        # 确保在 POST1 模式且读取了结果
        mapdl.run("/POST1")
        mapdl.set("LAST")
        
        import pyvista as pv
        pv.OFF_SCREEN = True
        
        # 取节点应力
        seqv = mapdl.post_processing.nodal_eqv_stress()
        
        # ⭐ 阶段3: 取"只含实体单元"的网格 (装配体安全)
        grid = _get_solid_grid(mapdl)
        
        # 健壮性检查
        if len(seqv) != grid.n_points:
            return {
                "status": "error",
                "message": (
                    f"网格节点数({grid.n_points})与应力数据数({len(seqv)})仍不一致。"
                    "可能是问题类型的单元构成超出当前可视化器支持的范围。"
                ),
            }
        
        grid.point_data["von_Mises"] = seqv
        
        plotter = pv.Plotter(off_screen=True, window_size=[1000, 700])
        plotter.add_mesh(
            grid,
            scalars="von_Mises",
            show_edges=True,
            cmap="jet",
            scalar_bar_args={"title": "von Mises (Pa)"},
        )
        # ⭐ 阶段3: 装配体用等轴视图, 能看到层叠结构
        plotter.view_isometric()
        plotter.screenshot(str(output_path))
        plotter.close()
        
        return {
            "status": "ok",
            "path": str(output_path),
            "message": f"应力云图已保存到 {output_path.name}",
        }
    
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": str(e)}


def save_displacement_plot(mapdl, filename: str = None) -> dict:
    """保存位移云图(总位移大小)"""
    try:
        if filename:
            output_path = OUTPUT_DIR / filename
        else:
            output_path = _make_filename("disp_plot")
        
        mapdl.run("/POST1")
        mapdl.set("LAST")
        
        import pyvista as pv
        import numpy as np
        pv.OFF_SCREEN = True
        
        # 取节点位移分量
        ux = mapdl.post_processing.nodal_displacement("X")
        uy = mapdl.post_processing.nodal_displacement("Y")
        uz = mapdl.post_processing.nodal_displacement("Z")
        u_norm = np.sqrt(ux**2 + uy**2 + uz**2)   # ⭐ 3D 装配体: 加 Z 分量
        
        # ⭐ 阶段3: 取"只含实体单元"的网格
        grid = _get_solid_grid(mapdl)
        
        if len(u_norm) != grid.n_points:
            return {
                "status": "error",
                "message": (
                    f"网格节点数({grid.n_points})与位移数据数({len(u_norm)})不一致。"
                ),
            }
        
        grid.point_data["displacement"] = u_norm
        
        plotter = pv.Plotter(off_screen=True, window_size=[1000, 700])
        plotter.add_mesh(
            grid,
            scalars="displacement",
            show_edges=True,
            cmap="viridis",
            scalar_bar_args={"title": "Displacement (m)"},
        )
        plotter.view_isometric()
        plotter.screenshot(str(output_path))
        plotter.close()
        
        return {
            "status": "ok",
            "path": str(output_path),
            "message": f"位移云图已保存到 {output_path.name}",
        }
    
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": str(e)}


# ----------- 单元测试 -----------
if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    
    from tools.apdl_generator import generate_apdl
    from tools.mapdl_executor import MAPDLRunner
    
    print("启动测试...")
    
    params = {
        "plate_w": 0.1, "plate_h": 0.06, "plate_t": 0.005,
        "hole_r": 0.005, "hole_x": 0.05, "hole_y": 0.03,
        "e_mod": 2.1e11, "nu": 0.3,
        "load_pres": -1.667e7, "mesh_size": 0.003,
    }
    
    apdl = generate_apdl("plate_with_hole", params)
    runner = MAPDLRunner()
    runner.run_script(apdl)
    
    print("\n出应力云图...")
    result1 = save_stress_plot(runner.get_mapdl())
    print(result1)
    
    print("\n出位移云图...")
    result2 = save_displacement_plot(runner.get_mapdl())
    print(result2)
    
    runner.close()
    print("\n✅ 测试完成,去 outputs 目录看 PNG")
