"""
可视化工具(PyVista 直接出图版本)
"""
import datetime
from pathlib import Path


OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)


def _make_filename(prefix: str, ext: str = "png") -> Path:
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return OUTPUT_DIR / f"{prefix}_{timestamp}.{ext}"


def save_stress_plot(mapdl, filename: str = None) -> dict:
    """保存 von Mises 应力云图到 PNG(绕开新可视化接口)"""
    try:
        if filename:
            output_path = OUTPUT_DIR / filename
        else:
            output_path = _make_filename("stress_plot")
        
        # 确保在 POST1 模式且读取了结果
        mapdl.run("/POST1")
        mapdl.set("LAST")
        
        # 方法 1:直接用底层 PyVista 出图
        import pyvista as pv
        pv.OFF_SCREEN = True   # 全局关闭弹窗
        
        # 取节点应力
        seqv = mapdl.post_processing.nodal_eqv_stress()
        
        # 拿网格(grid)
        grid = mapdl.mesh.grid
        grid.point_data["von_Mises"] = seqv
        
        # 出图
        plotter = pv.Plotter(off_screen=True, window_size=[1000, 700])
        plotter.add_mesh(
            grid,
            scalars="von_Mises",
            show_edges=True,
            cmap="jet",
            scalar_bar_args={"title": "von Mises (Pa)"},
        )
        plotter.view_xy()
        plotter.screenshot(str(output_path))
        plotter.close()
        
        return {
            "status": "ok",
            "path": str(output_path),
            "message": f"应力云图已保存到 {output_path.name}",
        }
    
    except Exception as e:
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
        pv.OFF_SCREEN = True
        
        # 取节点位移(各分量)
        ux = mapdl.post_processing.nodal_displacement("X")
        uy = mapdl.post_processing.nodal_displacement("Y")
        
        # 算总位移大小(NORM)
        import numpy as np
        u_norm = np.sqrt(ux**2 + uy**2)
        
        grid = mapdl.mesh.grid
        grid.point_data["displacement"] = u_norm
        
        plotter = pv.Plotter(off_screen=True, window_size=[1000, 700])
        plotter.add_mesh(
            grid,
            scalars="displacement",
            show_edges=True,
            cmap="viridis",
            scalar_bar_args={"title": "Displacement (m)"},
        )
        plotter.view_xy()
        plotter.screenshot(str(output_path))
        plotter.close()
        
        return {
            "status": "ok",
            "path": str(output_path),
            "message": f"位移云图已保存到 {output_path.name}",
        }
    
    except Exception as e:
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