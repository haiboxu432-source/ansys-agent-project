"""
含孔平板拉伸基线分析 - PyMAPDL 版本

这个脚本复现了 Day 3 在 ANSYS GUI 里手工跑通的算例。
预期结果:最大 von Mises 应力 ≈ 56.9 MPa

参考: examples/plate_baseline_clean.apdl
日期: 2026-05-14
"""

import time
from ansys.mapdl.core import launch_mapdl


# ====================================================================
# 参数定义
# ====================================================================
PLATE_W = 0.1      # 板长 (m), 100 mm
PLATE_H = 0.06     # 板宽 (m), 60 mm
PLATE_T = 0.005    # 板厚 (m), 5 mm

HOLE_R = 0.005     # 孔半径 (m), 5 mm
HOLE_X = 0.05      # 孔中心 X (m)
HOLE_Y = 0.03      # 孔中心 Y (m)

E_MOD = 2.1e11     # 弹性模量 (Pa), 210 GPa
NU = 0.3           # 泊松比

LOAD_FORCE = 5000  # 总拉力 (N)
# 计算等效面压力(负号表示拉力)
LOAD_PRES = -LOAD_FORCE / (PLATE_H * PLATE_T)

MESH_SIZE = 0.003  # 全局网格尺寸 (m), 3 mm

ANSYS_PATH = r"E:\ansys2022\ANSYS Inc\v221\ansys\bin\winx64\ANSYS221.exe"


# ====================================================================
# 启动 MAPDL
# ====================================================================
print("正在启动 ANSYS...")
start = time.time()
mapdl = launch_mapdl(exec_file=ANSYS_PATH)
print(f"启动耗时: {time.time() - start:.1f} 秒")
print(mapdl)
print()


# ====================================================================
# 预处理:几何、网格、材料
# ====================================================================
print("=" * 50)
print("阶段 1: 预处理")
print("=" * 50)

mapdl.clear()       # 清空数据库
mapdl.prep7()       # 进入预处理模块

# --- 单元类型: PLANE183 (8 节点平面应力+厚度) ---
mapdl.et(1, "PLANE183")
mapdl.keyopt(1, 3, 3)    # K3=3 平面应力带厚度

# --- 实常数: 板厚 ---
mapdl.r(1, PLATE_T)

# --- 材料: 结构钢 ---
mapdl.mp("EX", 1, E_MOD)
mapdl.mp("PRXY", 1, NU)

# --- 几何: 矩形 - 圆 = 带孔板 ---
mapdl.rectng(0, PLATE_W, 0, PLATE_H)
mapdl.cyl4(HOLE_X, HOLE_Y, HOLE_R)
mapdl.asba(1, 2)          # 用 1 号面 减 2 号面,生成 3 号面

# --- 网格 ---
mapdl.esize(MESH_SIZE)
mapdl.amesh("ALL")

# --- 检查网格 ---
n_nodes = mapdl.mesh.n_node
n_elem = mapdl.mesh.n_elem
print(f"网格节点数: {n_nodes}")
print(f"网格单元数: {n_elem}")


# ====================================================================
# 边界条件
# ====================================================================
print()
print("=" * 50)
print("阶段 2: 边界条件")
print("=" * 50)

# --- 左边固定: 选 X=0 的线,加全约束 ---
mapdl.lsel("S", "LOC", "X", 0)
mapdl.dl("ALL", "", "ALL")

# --- 右边拉力: 选 X=PLATE_W 的线,加负压力(向外) ---
mapdl.lsel("S", "LOC", "X", PLATE_W)
mapdl.sfl("ALL", "PRES", LOAD_PRES)

# --- 恢复全选 ---
mapdl.allsel()

print(f"左边: 全自由度约束")
print(f"右边: 面压力 {LOAD_PRES:.3e} Pa (等效拉力 {LOAD_FORCE} N)")


# ====================================================================
# 求解
# ====================================================================
print()
print("=" * 50)
print("阶段 3: 求解")
print("=" * 50)

mapdl.finish()           # 退出 PREP7
mapdl.run("/SOL")        # 进入求解模块
mapdl.antype("STATIC")   # 静力分析

print("求解中...")
solve_start = time.time()
mapdl.solve()
solve_time = time.time() - solve_start
mapdl.finish()
print(f"求解完成,耗时 {solve_time:.1f} 秒")


# ====================================================================
# 后处理
# ====================================================================
print()
print("=" * 50)
print("阶段 4: 后处理")
print("=" * 50)

mapdl.run("/POST1")
mapdl.set("LAST")        # 读取最后一个载荷步

# --- 提取最大应力和位移 ---
max_seqv = mapdl.post_processing.nodal_eqv_stress().max()
max_disp = mapdl.post_processing.nodal_displacement("ALL").max()


# ====================================================================
# 输出结果
# ====================================================================
print()
print("=" * 50)
print("结果")
print("=" * 50)
print(f"最大 von Mises 应力 = {max_seqv:.3e} Pa = {max_seqv/1e6:.2f} MPa")
print(f"最大位移            = {max_disp:.3e} m  = {max_disp*1e6:.2f} μm")
print("=" * 50)


# --- 与 GUI 基线对比 ---
BASELINE_SEQV = 56.9e6   # Day 3 GUI 跑出的标准答案
error_pct = abs(max_seqv - BASELINE_SEQV) / BASELINE_SEQV * 100
print(f"\nGUI 基线值: {BASELINE_SEQV/1e6:.2f} MPa")
print(f"误差: {error_pct:.2f}%")

if error_pct < 5:
    print("✅ 与 GUI 基线一致,PyMAPDL 复现成功!")
else:
    print("❌ 与 GUI 基线偏差较大,检查脚本!")


# ====================================================================
# 收尾
# ====================================================================
mapdl.exit()
print("\nANSYS 已关闭。")