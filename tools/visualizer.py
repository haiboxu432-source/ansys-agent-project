"""
可视化工具(PyVista 直接出图版本)

v3 - 阶段3 hotfix:
  在 SOLID 185/186/187 之外加入 PLANE183, 修复含孔板可视化回归。
  
  原 v2 只选 SOLID 实体单元, 适合 L 支架和装配体,
  但含孔板用的是 PLANE183 平面单元, 被排除导致空网格。
  
  本版兼容所有当前问题类型:
    - PLANE183:  含孔板 (2D 平面应力)
    - SOLID185:  堆叠双板装配体
    - SOLID187:  L 型支架 (3D)
"""
import datetime
from pathlib import Path


OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)


def _make_filename(prefix: str, ext: str = "png") -> Path:
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return OUTPUT_DIR / f"{prefix}_{timestamp}.{ext}"


def _get_visualizable_grid(mapdl):
    """
    取"只含可视化结构单元"的网格 - 排除接触面单元 (TARGE170/CONTA174)。
    
    支持的单元类型:
      - 183 (PLANE183): 2D 平面单元, 含孔板用
      - 185 (SOLID185): 3D 六面体, 堆叠双板装配体用
      - 186 (SOLID186): 3D 二次六面体 (备用)
      - 187 (SOLID187): 3D 二次四面体, L 型支架用
    
    必须排除的单元类型:
      - 170 (TARGE170): 目标面单元 (零厚度, 没应力数据)
      - 174 (CONTA174): 接触面单元 (零厚度, 没应力数据)
    """
    mapdl.run("/PREP7")
    mapdl.allsel("ALL")
    
    # 第一个用 S (select), 后续用 A (additionally select)
    mapdl.esel("S", "ENAME", "", 183)   # ⭐ 含孔板 PLANE183
    mapdl.esel("A", "ENAME", "", 185)
    mapdl.esel("A", "ENAME", "", 186)
    mapdl.esel("A", "ENAME", "", 187)
    mapdl.nsle("S")
    
    grid = mapdl.mesh.grid.copy()
    mapdl.allsel("ALL")
    return grid


def save_stress_plot(mapdl, filename: str = None) -> dict:
    """保存 von Mises 应力云图到 PNG"""
    try:
        if filename:
            output_path = OUTPUT_DIR / filename
        else:
            output_path = _make_filename("stress_plot")
        
        mapdl.run("/POST1")
        mapdl.set("LAST")
        
        import pyvista as pv
        pv.OFF_SCREEN = True
        
        seqv = mapdl.post_processing.nodal_eqv_stress()
        grid = _get_visualizable_grid(mapdl)
        
        if len(seqv) != grid.n_points:
            return {
                "status": "error",
                "message": (
                    f"网格节点数({grid.n_points})与应力数据数({len(seqv)})不一致。"
                    "可能的原因: 问题模板用了 _get_visualizable_grid 未涵盖的单元类型。"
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
        
        ux = mapdl.post_processing.nodal_displacement("X")
        uy = mapdl.post_processing.nodal_displacement("Y")
        uz = mapdl.post_processing.nodal_displacement("Z")
        u_norm = np.sqrt(ux**2 + uy**2 + uz**2)
        
        grid = _get_visualizable_grid(mapdl)
        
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
