"""
============================================================
真实 CAD 件: STEP -> 网格 -> CDB -> 求解 全流程管线
============================================================

把之前逐步验证通过的流程整合成两个函数:
    step_to_cdb(step_path, cdb_path, mesh_min, mesh_max)
        STEP -> gmsh(粘合+二阶四面体网格) -> pyvista -> ANSYS CDB
    solve_cad(mapdl, cdb_path, step_path, load_n)
        读 CDB -> 自动特征 BC -> 求解 -> 返回结果 dict (含 bc_checks)

设计上与规则件管线呼应:
    规则件: get_bc_zones -> build_bc_commands -> 求解
    真实件: plan_bc(特征识别) -> 自动选节点 -> 求解
两者都遵循"语义/特征 -> 坐标 -> 选择 -> 自检"。

依赖: gmsh, pyvista, ansys-mapdl-reader, ansys-mapdl-core
材料默认: 结构钢 (mm 制, E=2.1e5 MPa, nu=0.3)
"""
import os
from typing import Dict, Any, Optional

from cad.feature_bc import plan_bc


# ============================================================
# 阶段一: STEP -> CDB 网格文件
# ============================================================
def step_to_cdb(step_path: str, cdb_path: str,
                mesh_min: float = 5.0, mesh_max: float = 12.0) -> Dict[str, Any]:
    """
    用 gmsh 把 STEP 转成 ANSYS CDB 网格文件。

    要点(均为踩坑后的稳妥做法):
      - fragment 粘合多体为连通整体(焊接件假设)
      - 所有体归入单一物理组(规避 meshio cell_sets 越界 bug)
      - 二阶四面体(对应 SOLID187)
      - 经 pyvista 转 CDB

    Returns
    -------
    {"n_node": int, "n_cell": int, "cdb_path": str}
    """
    import gmsh
    gmsh.initialize()
    try:
        gmsh.open(step_path)

        vols = gmsh.model.getEntities(3)
        n_vol = len(vols)
        if n_vol > 1:
            gmsh.model.occ.fragment(vols, [])
            gmsh.model.occ.synchronize()

        # 所有体归入单一物理组 -> 规避 meshio cell_sets bug
        all_vols = [v[1] for v in gmsh.model.getEntities(3)]
        gmsh.model.addPhysicalGroup(3, all_vols, tag=1, name="part")

        gmsh.option.setNumber("Mesh.MeshSizeMin", mesh_min)
        gmsh.option.setNumber("Mesh.MeshSizeMax", mesh_max)
        gmsh.option.setNumber("Mesh.ElementOrder", 2)      # 二阶
        gmsh.option.setNumber("Mesh.Algorithm3D", 1)       # Delaunay

        gmsh.model.mesh.generate(3)

        msh_path = os.path.splitext(cdb_path)[0] + ".msh"
        gmsh.write(msh_path)
    finally:
        gmsh.finalize()

    # msh -> CDB
    import pyvista as pv
    try:
        mesh = pv.read(msh_path)
    except Exception:
        # 退路: meshio 手动取四面体
        import meshio, numpy as np, vtk
        m = meshio.read(msh_path)
        cells = celltype = None
        for cb in m.cells:
            if cb.type in ("tetra10", "tetra"):
                cells, celltype = cb.data, cb.type
                break
        if cells is None:
            raise RuntimeError("网格中未找到四面体单元")
        n_per = cells.shape[1]
        vtk_type = vtk.VTK_QUADRATIC_TETRA if n_per == 10 else vtk.VTK_TETRA
        cell_arr = np.hstack([np.full((len(cells), 1), n_per), cells]).astype(np.int64).ravel()
        celltypes = np.full(len(cells), vtk_type, dtype=np.uint8)
        mesh = pv.UnstructuredGrid(cell_arr, celltypes, m.points)

    from ansys.mapdl.reader import save_as_archive
    save_as_archive(cdb_path, mesh)

    return {"n_node": mesh.n_points, "n_cell": mesh.n_cells, "cdb_path": cdb_path}


# ============================================================
# 阶段二: 读 CDB -> 自动特征 BC -> 求解
# ============================================================
def solve_cad(mapdl, cdb_path: str, step_path: str,
              load_n: float = 10000.0,
              e_mod: float = 2.1e5, nu: float = 0.3,
              sel_tol: float = 12.0) -> Dict[str, Any]:
    """
    在已启动的 mapdl 实例上: 读 CDB 网格, 用特征识别自动施加 BC, 求解。

    Parameters
    ----------
    mapdl : 已 launch_mapdl() 的实例
    cdb_path : step_to_cdb 产出的 CDB
    step_path : 原始 STEP (用于特征识别)
    load_n : 总载荷 (N), 施加在受载销孔区, 默认沿 +Y
    e_mod, nu : 材料 (mm 制)
    sel_tol : 选节点的坐标容差 (mm)

    Returns
    -------
    {
      "status": "ok"/"error",
      "max_von_mises_mpa": float,
      "n_node": int, "n_elem": int,
      "bc_checks": [ {check,target,status,detail}, ... ],   # 方向三自检
      "bc_plan_summary": str,
      "nodal_eqv": np.ndarray (可选, 供出云图),
      "grid": pyvista grid (可选, 供出云图),
    }
    """
    import numpy as np

    # ---- 特征识别 BC 规划 (方向四 + 方向一) ----
    plan = plan_bc(step_path)

    # ---- 读 CDB + 材料 + 形状检查放宽 ----
    mapdl.clear()
    mapdl.prep7()
    mapdl.shpp("LSTET", "ON")     # 二阶四面体: 积分点采样
    mapdl.shpp("OFF", "JACRAT")   # 放宽雅可比检查(导入网格常有畸变单元)
    mapdl.cdread("db", cdb_path)

    mapdl.et(1, "SOLID187")
    mapdl.mp("EX", 1, e_mod)
    mapdl.mp("PRXY", 1, nu)
    mapdl.allsel()
    mapdl.emodif("ALL", "MAT", 1)    # 统一材料号(CDB 可能带杂乱号)
    mapdl.emodif("ALL", "TYPE", 1)

    n_node = mapdl.mesh.n_node
    n_elem = mapdl.mesh.n_elem

    bbox = plan["bbox"]
    bc_checks = []

    # ---- 固定: 顶面安装孔区 (Z 顶面一带) ----
    mapdl.allsel()
    mapdl.nsel("S", "LOC", "Z", bbox[5] - sel_tol, bbox[5] + 1)
    n_fix = int(mapdl.get_value("node", 0, "count"))
    if n_fix > 0:
        mapdl.d("ALL", "ALL", 0)
    bc_checks.append({
        "check": "固定约束选择集非空", "target": "顶面安装孔区 (z_top)",
        "status": "pass" if n_fix > 0 else "fail",
        "detail": f"选中 {n_fix} 个节点" + ("" if n_fix > 0 else " — 未选中, BC 可能失效"),
    })

    # ---- 受载: 远端销孔区 (Y 代表平面一带), 施加 +Y 力 ----
    mapdl.allsel()
    load_y = plan["load_center_y"]
    mapdl.nsel("S", "LOC", "Y", load_y - sel_tol, load_y + sel_tol)
    n_load = int(mapdl.get_value("node", 0, "count"))
    if n_load > 0:
        mapdl.f("ALL", "FY", load_n / n_load)
    bc_checks.append({
        "check": "载荷选择集非空", "target": "远端销孔区 (load holes)",
        "status": "pass" if n_load > 0 else "fail",
        "detail": f"选中 {n_load} 个节点, 施加总载荷 {load_n:.0f} N" + ("" if n_load > 0 else " — 未选中!"),
    })

    # ---- 刚体约束充分性 ----
    bc_checks.append({
        "check": "刚体自由度约束", "target": "整体结构",
        "status": "pass" if n_fix > 0 else "warn",
        "detail": "固定区已约束刚体位移" if n_fix > 0 else "无有效固定, 可能刚体漂移",
    })

    mapdl.allsel()

    # ---- 求解 ----
    try:
        mapdl.run("/SOL")
        mapdl.antype("STATIC")
        mapdl.solve()
        mapdl.finish()
    except Exception as e:
        return {"status": "error", "message": str(e),
                "bc_checks": bc_checks, "bc_plan_summary": plan["summary"]}

    # ---- 取应力 ----
    mapdl.run("/POST1")
    mapdl.set("LAST")
    seqv = mapdl.post_processing.nodal_eqv_stress()
    max_vm = float(np.nanmax(seqv))

    # grid 供出云图
    grid = mapdl.mesh.grid
    grid["von_Mises_MPa"] = seqv

    return {
        "status": "ok",
        "max_von_mises_mpa": round(max_vm, 2),
        "n_node": n_node, "n_elem": n_elem,
        "bc_checks": bc_checks,
        "bc_plan_summary": plan["summary"],
        "nodal_eqv": seqv,
        "grid": grid,
    }


# ============================================================
# 出云图 (独立函数, 用 pyvista 离屏渲染)
# ============================================================
def save_stress_plot(grid, png_path: str) -> bool:
    """把 solve_cad 返回的 grid 渲染成应力云图 PNG。"""
    try:
        import pyvista as pv
        pv.OFF_SCREEN = True
        p = pv.Plotter(off_screen=True)
        p.add_mesh(grid, scalars="von_Mises_MPa", cmap="jet",
                   scalar_bar_args={"title": "von Mises (MPa)"})
        p.view_isometric()
        p.screenshot(png_path, window_size=[1400, 1000])
        return True
    except Exception as e:
        print(f"出云图失败: {e}")
        return False


def save_stress_3d_html(grid, html_path: str) -> bool:
    """
    把 grid 导出成交互式 3D HTML (浏览器可旋转/缩放)。
    需要 trame; 若未安装则优雅降级 (返回 False, 不影响主流程)。
    """
    try:
        import pyvista as pv
        pv.OFF_SCREEN = True
        p = pv.Plotter(off_screen=True)
        p.add_mesh(grid, scalars="von_Mises_MPa", cmap="jet",
                   show_edges=False, scalar_bar_args={"title": "von Mises (MPa)"})
        p.view_isometric()
        p.export_html(html_path)   # 需要 trame
        return True
    except ImportError:
        print("[提示] 未安装 trame, 跳过 3D HTML 导出。"
              "如需 3D 交互图: pip install trame trame-vtk trame-vuetify")
        return False
    except Exception as e:
        print(f"3D HTML 导出失败: {e}")
        return False


# ============================================================
# 端到端便捷入口
# ============================================================
def run_step_simulation(step_path: str, load_n: float = 10000.0,
                        work_dir: Optional[str] = None,
                        make_plot: bool = True,
                        port: Optional[int] = None) -> Dict[str, Any]:
    """
    一行打通: STEP 文件 -> 应力结果 (+可选云图)。

    供 Agent 工具层调用。内部自启动/退出 mapdl。

    port : 指定 MAPDL gRPC 端口。在已有 MAPDL 实例占用默认 50052 时,
           传一个不同端口(如 50055)以启动独立实例, 避免端口冲突。
    """
    from ansys.mapdl.core import launch_mapdl

    work_dir = work_dir or os.path.dirname(os.path.abspath(step_path))
    base = os.path.splitext(os.path.basename(step_path))[0]
    cdb_path = os.path.join(work_dir, base + ".cdb")
    png_path = os.path.join(work_dir, base + "_stress.png")

    # 1) STEP -> CDB
    mesh_info = step_to_cdb(step_path, cdb_path)

    # 2) 求解 (指定端口避免与主进程的 MAPDL 实例冲突)
    launch_kwargs = {}
    if port is not None:
        launch_kwargs["port"] = port
    mapdl = launch_mapdl(**launch_kwargs)
    try:
        result = solve_cad(mapdl, cdb_path, step_path, load_n=load_n)
        # 3) 云图: 同时出 2D PNG 和 3D 交互 HTML
        if make_plot and result.get("status") == "ok":
            ok = save_stress_plot(result["grid"], png_path)
            result["stress_png"] = png_path if ok else None
            html_path = os.path.join(work_dir, base + "_stress_3d.html")
            ok3d = save_stress_3d_html(result["grid"], html_path)
            result["stress_html"] = html_path if ok3d else None
    finally:
        mapdl.exit()

    result["mesh_info"] = mesh_info
    # grid/nodal_eqv 不便序列化, 出图后移除
    result.pop("grid", None)
    result.pop("nodal_eqv", None)
    return result


def run_step_simulation_with_mapdl(mapdl, step_path: str, load_n: float = 10000.0,
                                   work_dir: Optional[str] = None,
                                   make_plot: bool = True) -> Dict[str, Any]:
    """
    复用"已经启动好"的 mapdl 实例做 CAD 仿真 (不自启动)。

    用于 Streamlit / Agent 场景: launch_mapdl() 只能在主线程注册信号,
    而 Streamlit 回调在工作线程, 自启动会报
    'signal only works in main thread'。
    因此复用 Agent 在主线程初始化好的 mapdl 实例 (经 runner.get_mapdl() 取得),
    与规则件 run_simulation 走同一实例。

    Parameters
    ----------
    mapdl : 已 launch 的 mapdl 实例 (来自 runner.get_mapdl())
    其余同 run_step_simulation。
    """
    work_dir = work_dir or os.path.dirname(os.path.abspath(step_path))
    base = os.path.splitext(os.path.basename(step_path))[0]
    cdb_path = os.path.join(work_dir, base + ".cdb")
    png_path = os.path.join(work_dir, base + "_stress.png")

    # 1) STEP -> CDB (纯 gmsh+pyvista, 无 mapdl, 不受线程限制)
    mesh_info = step_to_cdb(step_path, cdb_path)

    # 2) 用传入的 mapdl 求解 (不自启动, 不退出 —— 实例归 Agent 管理)
    result = solve_cad(mapdl, cdb_path, step_path, load_n=load_n)

    # 3) 云图
    if make_plot and result.get("status") == "ok":
        ok = save_stress_plot(result["grid"], png_path)
        result["stress_png"] = png_path if ok else None

    result["mesh_info"] = mesh_info
    result.pop("grid", None)
    result.pop("nodal_eqv", None)
    return result


if __name__ == "__main__":
    import sys
    step = sys.argv[1] if len(sys.argv) > 1 else r"E:\ansys-agent-project\t\bracket.step"
    load = float(sys.argv[2]) if len(sys.argv) > 2 else 10000.0
    print(f"分析 STEP: {step}, 载荷 {load} N\n")
    res = run_step_simulation(step, load_n=load)
    print("\n=== 结果 ===")
    print(f"状态: {res['status']}")
    if res["status"] == "ok":
        print(f"最大 von Mises 应力: {res['max_von_mises_mpa']} MPa")
        print(f"网格: {res['n_node']} 节点, {res['n_elem']} 单元")
        print(f"特征识别: {res['bc_plan_summary']}")
        print("边界条件自检:")
        for ck in res["bc_checks"]:
            flag = {"pass": "✅", "warn": "⚠️", "fail": "❌"}[ck["status"]]
            print(f"  {flag} {ck['check']} ({ck['target']}): {ck['detail']}")
        if res.get("stress_png"):
            print(f"云图: {res['stress_png']}")
