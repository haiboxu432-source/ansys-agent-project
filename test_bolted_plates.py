"""
场景 7: bolted_plates.apdl 单独验证
预期: LS1 预紧产生 ~358 MPa 螺栓杆应力, LS2 摩擦顶住推力
"""
from ansys.mapdl.core import launch_mapdl
from tools.apdl_generator import generate_apdl

params = {
    # 板几何 (上下板同尺寸, 100×60×10mm)
    'plate_l': 0.10,
    'plate_w': 0.06,
    'plate_t': 0.01,
    # M8 螺栓
    'bolt_r_shaft': 0.004,   # 杆半径 4mm
    'bolt_r_head':  0.006,   # 头/尾半径 6mm
    'bolt_h_head':  0.005,   # 头/尾厚度 5mm
    # 材料
    'e_mod': 2.1e11, 'nu': 0.3, 'mu': 0.2,
    # 载荷
    'preload':    18000.0,   # 预紧力 18 kN (注意: N, 不是 Pa!)
    'shear_pres':  5.0e6,    # 剪切推力 5 MPa
    # 网格
    'mesh_size_plate': 0.008,
    'mesh_size_bolt':  0.002,
}

apdl_script = generate_apdl('bolted_plates', params)
print(f"APDL 脚本生成: {len(apdl_script.splitlines())} 行\n")

print("启动 MAPDL...")
mapdl = launch_mapdl(override=True, loglevel="WARNING")
print(f"MAPDL 版本: {mapdl.version}\n")

print("执行 APDL 脚本 (PRETS179 + 5 接触对 + 双 loadstep, 预计 30-45 分钟)...")
try:
    output = mapdl.input_strings(apdl_script)
    with open('ansys_output_bolt.log', 'w', encoding='utf-8') as f:
        f.write(output)
    print("✅ APDL 执行完成\n")
except Exception as e:
    print(f"❌ APDL 执行抛出异常: {e}")
    try:
        with open('ansys_output_bolt.log', 'w', encoding='utf-8') as f:
            f.write(mapdl._response)
    except:
        pass

# 单元统计
print("========== 单元统计 ==========")
for et, name in [(1, "SOLID185"), (2, "TARGE170"), 
                 (3, "CONTA174_friction"), (4, "CONTA174_bond_head"),
                 (5, "CONTA174_bond_nut"), (6, "PRETS179")]:
    try:
        mapdl.esel('S', 'TYPE', '', et)
        print(f"  Type {et} ({name}): {mapdl.mesh.n_elem} 单元")
    except:
        print(f"  Type {et} ({name}): 查询失败")
mapdl.allsel()

# 求解结果
print("\n========== 求解结果 ==========")
try:
    mapdl.post1()
    import numpy as np
    
    # LS1: 仅预紧
    mapdl.set(1, 'LAST')
    stress_ls1 = mapdl.post_processing.nodal_eqv_stress()
    print(f"[LS1 仅预紧 {params['preload']/1000:.0f} kN]")
    print(f"  最大 von Mises: {stress_ls1.max() / 1e6:.2f} MPa  (预期 ~358 MPa, 螺栓杆内)")
    print(f"  平均应力:       {stress_ls1.mean() / 1e6:.2f} MPa")
    
    # LS2: 预紧 + 剪切
    mapdl.set(2, 'LAST')
    stress_ls2 = mapdl.post_processing.nodal_eqv_stress()
    ux = mapdl.post_processing.nodal_displacement('X')
    uy = mapdl.post_processing.nodal_displacement('Y')
    uz = mapdl.post_processing.nodal_displacement('Z')
    u_total = np.sqrt(ux**2 + uy**2 + uz**2)
    
    print(f"\n[LS2 预紧 + 剪切 {params['shear_pres']/1e6:.0f} MPa]")
    print(f"  最大 von Mises: {stress_ls2.max() / 1e6:.2f} MPa")
    print(f"  平均应力:       {stress_ls2.mean() / 1e6:.2f} MPa")
    print(f"  最大总位移:     {u_total.max() * 1e6:.2f} μm")
    print(f"  最大 X 位移:    {abs(ux).max() * 1e6:.2f} μm")
    
    # 检查上板的剪切滑移 (上板底面节点的 X 位移)
    mapdl.nsel('S', 'LOC', 'Z', params['plate_t'] - 1e-5, params['plate_t'] + 1e-5)
    mapdl.nsel('R', 'LOC', 'X', 0.001, params['plate_l'] - 0.001)  # 排除螺栓区
    ux_top = mapdl.post_processing.nodal_displacement('X')
    print(f"  上板底面 X 位移: 最大 {abs(ux_top).max() * 1e6:.2f} μm  (这是真正的滑移量)")
    mapdl.allsel()
    
except Exception as e:
    print(f"应力查询失败: {e}")

mapdl.exit()
print("\n完成. 把控制台输出和 ansys_output_bolt.log 都发我.")