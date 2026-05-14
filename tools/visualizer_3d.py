"""
3D 交互式应力可视化 (Day 7 核心 4)

把 ANSYS 求解后的网格 + 应力数据导出为可旋转/缩放的 HTML,
浏览器里用鼠标就能交互。

技术栈:
  - PyMAPDL: 提供 mesh.grid 和 post_processing.nodal_eqv_stress
  - PyVista: 在 off_screen 模式下渲染 + export_html
  - trame: PyVista 内部用它生成 three.js HTML
"""
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent.parent
OUTPUT_DIR = ROOT / "outputs" / "3d"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def save_stress_3d_html(mapdl) -> dict:
    """
    导出最近一次仿真的 3D 应力云图为 HTML 文件。

    Parameters
    ----------
    mapdl : PyMAPDL 的 Mapdl 实例(来自 runner.get_mapdl())

    Returns
    -------
    {"status": "ok",    "path": "outputs/3d/stress_3d_XXXX.html"}
    或
    {"status": "error", "message": "..."}
    """
    try:
        import pyvista as pv
    except ImportError as e:
        return {"status": "error", "message": f"PyVista 未安装: {e}"}

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = OUTPUT_DIR / f"stress_3d_{timestamp}.html"

    try:
        # ============================================================
        # 1. 从 MAPDL 提取网格
        # ============================================================
        # mapdl.mesh.grid 返回 PyVista UnstructuredGrid
        # 必须深拷贝, 否则修改 scalars 会影响 MAPDL 内部状态
        mesh = mapdl.mesh.grid.copy()

        if mesh.n_points == 0:
            return {"status": "error", "message": "网格为空, 请先 run_simulation"}

        # ============================================================
        # 2. 从 MAPDL 提取节点 von Mises 应力
        # ============================================================
        # 确保在后处理状态
        try:
            mapdl.post1()
        except Exception:
            pass  # 已经在 post1 也没关系

        stress = mapdl.post_processing.nodal_eqv_stress()
        if len(stress) != mesh.n_points:
            return {
                "status": "error",
                "message": f"应力数据点数({len(stress)})与网格节点数({mesh.n_points})不一致",
            }

        mesh["Von Mises Stress (Pa)"] = stress

        # ============================================================
        # 3. 用 PyVista 渲染
        # ============================================================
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

        # 默认等轴侧视图(对薄板效果好)
        plotter.view_isometric()
        plotter.camera.zoom(1.2)

        # ============================================================
        # 4. 导出为可交互的 HTML
        # ============================================================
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
