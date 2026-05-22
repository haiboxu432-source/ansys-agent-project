"""
3D 交互式应力可视化

v3 - 阶段3 hotfix:
  加入 PLANE183, 修复含孔板 3D 可视化回归。
"""
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent.parent
OUTPUT_DIR = ROOT / "outputs" / "3d"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _get_visualizable_grid(mapdl):
    """只取可视化结构单元的网格 (排除 TARGE170/CONTA174)。
    
    支持: PLANE183, SOLID185, SOLID186, SOLID187
    """
    mapdl.run("/PREP7")
    mapdl.allsel("ALL")
    mapdl.esel("S", "ENAME", "", 183)   # ⭐ 含孔板 PLANE183
    mapdl.esel("A", "ENAME", "", 185)
    mapdl.esel("A", "ENAME", "", 186)
    mapdl.esel("A", "ENAME", "", 187)
    mapdl.nsle("S")
    grid = mapdl.mesh.grid.copy()
    mapdl.allsel("ALL")
    return grid


def save_stress_3d_html(mapdl) -> dict:
    """导出最近一次仿真的 3D 应力云图为 HTML 文件。"""
    try:
        import pyvista as pv
    except ImportError as e:
        return {"status": "error", "message": f"PyVista 未安装: {e}"}

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = OUTPUT_DIR / f"stress_3d_{timestamp}.html"

    try:
        mesh = _get_visualizable_grid(mapdl)

        if mesh.n_points == 0:
            return {"status": "error", "message": "网格为空, 请先 run_simulation"}

        try:
            mapdl.post1()
        except Exception:
            pass

        stress = mapdl.post_processing.nodal_eqv_stress()
        if len(stress) != mesh.n_points:
            return {
                "status": "error",
                "message": (
                    f"应力数据点数({len(stress)})与可视化网格节点数({mesh.n_points})不一致。"
                    "请检查问题模板的单元构成。"
                ),
            }

        mesh["Von Mises Stress (Pa)"] = stress

        plotter = pv.Plotter(off_screen=True, window_size=[1000, 700])
        plotter.add_mesh(
            mesh,
            scalars="Von Mises Stress (Pa)",
            cmap="jet",
            show_edges=True,
            edge_color="black",
            line_width=1,
            scalar_bar_args={
                "title": "Von Mises Stress (Pa)",
                "n_labels": 5,
                "label_font_size": 14,
                "title_font_size": 16,
                "vertical": False,
                "position_x": 0.2,
                "position_y": 0.02,
                "width": 0.6,
            },
        )
        plotter.add_axes(interactive=True, line_width=3)
        plotter.background_color = "white"
        plotter.view_isometric()
        plotter.camera.zoom(1.2)

        plotter.export_html(str(out_path))
        plotter.close()

        return {
            "status": "ok",
            "path": str(out_path.relative_to(ROOT)).replace("\\", "/"),
            "message": f"3D 交互模型已生成: {out_path.name}",
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "message": f"3D 导出失败: {type(e).__name__}: {e}",
        }
