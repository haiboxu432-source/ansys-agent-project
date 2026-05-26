"""
可视化工具(PyVista 直接出图版本)

v4 - 阶段6 多物理场升级:
  在白名单中加入 SOLID226 / SOLID227 (耦合场单元), 修复 plate_thermal
  的可视化兼容性问题。纯追加, 对前 6 个问题类型完全无影响。

  兼容的单元类型:
    - PLANE183:        含孔板 (2D 平面应力)
    - SOLID185:        堆叠双板/T形板/L支架装配/螺栓预紧
    - SOLID186/187:    L 型支架 (3D)
    - SOLID226/227:    ⭐ 新增, 热-结构耦合 plate_thermal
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
      - 183 (PLANE183):  2D 平面单元 (含孔板)
      - 185 (SOLID185):  3D 8-node 六面体 (装配体)
      - 186 (SOLID186):  3D 20-node 六面体
      - 187 (SOLID187):  3D 10-node 四面体 (L 型支架)
      - 226 (SOLID226):  ⭐ 耦合场 20-node 六面体 (plate_thermal)
      - 227 (SOLID227):  ⭐ 耦合场 10-node 四面体 (备用, 未来多物理场)
    
    必须排除:
      - 170 (TARGE170), 174 (CONTA174): 零厚度接触面单元, 没应力数据
    """
    mapdl.run("/PREP7")
    mapdl.allsel("ALL")
    
    # 结构单元
    mapdl.esel("S", "ENAME", "", 183)
    mapdl.esel("A", "ENAME", "", 185)
    mapdl.esel("A", "ENAME", "", 186)
    mapdl.esel("A", "ENAME", "", 187)
    # 耦合场单元 (v4 新增, 多物理场需要)
    mapdl.esel("A", "ENAME", "", 226)
    mapdl.esel("A", "ENAME", "", 227)
    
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
