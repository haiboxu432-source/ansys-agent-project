"""
plate_thermal 验证脚本 (阶段 6 第一步)
预期: 单次 SOLVE 同时得到温度场和应力场
  - 温度: 100 degC (左) 到 20 degC (右) 线性梯度
  - 应力: 左边固定端 ~150-200 MPa (受约束的热膨胀)
  - 位移: 右端自由膨胀 ~30-50 um 沿 +X
"""
from ansys.mapdl.core import launch_mapdl
from tools.apdl_generator import generate_apdl
import numpy as np

params = {
    'plate_l':   0.10,
    'plate_w':   0.06,
    'plate_t':   0.005,
    'e_mod':     2.1e11,
    'nu':        0.3,
    'alpha':     12.0e-6,
    'k_cond':    50.0,
    'rho':       7850.0,
    'c_spec':    480.0,
    't_ref':     20.0,
    'temp_hot':  100.0,
    'temp_cold': 20.0,
    'mesh_size': 0.005,
}

apdl_script = generate_apdl('plate_thermal', params)
print(f"APDL 脚本生成: {len(apdl_script.splitlines())} 行\n")

print("启动 MAPDL...")
mapdl = launch_mapdl(override=True, loglevel="WARNING")
print(f"MAPDL 版本: {mapdl.version}\n")

print("执行 APDL 脚本 (热-结构耦合稳态求解)...")
try:
    output = mapdl.input_strings(apdl_script)
    with open('ansys_output_thermal.log', 'w', encoding='utf-8') as f:
        f.write(output)
    print("APDL 执行完成\n")
except Exception as e:
    print(f"APDL 执行异常: {e}")
    try:
        with open('ansys_output_thermal.log', 'w', encoding='utf-8') as f:
            f.write(mapdl._response)
    except:
        pass

# Element statistics
print("========== 单元统计 ==========")
try:
    mapdl.esel('S', 'TYPE', '', 1)
    print(f"  SOLID226 (耦合场): {mapdl.mesh.n_elem} 单元")
    mapdl.allsel()
except Exception as e:
    print(f"  单元查询失败: {e}")

# Results
print("\n========== 求解结果 ==========")
try:
    mapdl.post1()
    mapdl.set('LAST')
    
    # Stress field
    stress = mapdl.post_processing.nodal_eqv_stress()
    print(f"应力场:")
    print(f"  最大 von Mises: {stress.max() / 1e6:.2f} MPa  (预期 100-200 MPa, 在固定端附近)")
    print(f"  平均应力:       {stress.mean() / 1e6:.2f} MPa")
    print(f"  最小应力:       {stress.min() / 1e6:.2f} MPa")
    
    # Temperature field
    print(f"\n温度场:")
    try:
        # Try preferred API
        temp = mapdl.post_processing.nodal_temperature()
        print(f"  最大温度: {temp.max():.2f} degC  (预期 100, 左面)")
        print(f"  最小温度: {temp.min():.2f} degC  (预期 20, 右面)")
        print(f"  温差:     {temp.max() - temp.min():.2f} degC")
    except AttributeError:
        # Fallback if API not available
        print("  (PyMAPDL 版本不支持 nodal_temperature(), 跳过温度查询)")
        print("  可以在 APDL 里手动查询: 在 /POST1 用 PRNSOL,TEMP")
    
    # Displacement field
    ux = mapdl.post_processing.nodal_displacement('X')
    uy = mapdl.post_processing.nodal_displacement('Y')
    uz = mapdl.post_processing.nodal_displacement('Z')
    u_total = np.sqrt(ux**2 + uy**2 + uz**2)
    print(f"\n位移场:")
    print(f"  最大总位移:   {u_total.max() * 1e6:.2f} um")
    print(f"  最大 X 位移:  {abs(ux).max() * 1e6:.2f} um  (右端膨胀)")
    print(f"  最大 Y 位移:  {abs(uy).max() * 1e6:.2f} um")
    print(f"  最大 Z 位移:  {abs(uz).max() * 1e6:.2f} um")
    
except Exception as e:
    print(f"后处理失败: {e}")

mapdl.exit()
print("\n完成. 把控制台输出和 ansys_output_thermal.log 都发我.")
