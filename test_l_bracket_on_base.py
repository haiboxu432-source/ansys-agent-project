"""
阶段 C: l_bracket_on_base.apdl 单独验证
预期: 双 loadstep 求解成功, LS1 纯压, LS2 加推力但摩擦力顶住
"""
from ansys.mapdl.core import launch_mapdl
from tools.apdl_generator import generate_apdl

params = {
    # L 支架几何
    'arm_v_h':       0.10,    # 竖直臂高 100mm
    'arm_v_w':       0.02,    # 竖直臂宽 20mm
    'arm_h_l':       0.08,    # 水平臂长 80mm
    'arm_h_w':       0.02,    # 水平臂高 20mm
    'bracket_depth': 0.02,    # L 支架 Y 厚度 20mm
    # 底板几何
    'base_l':        0.15,    # 底板长 150mm
    'base_w':        0.06,    # 底板宽 60mm
    'base_t':        0.01,    # 底板厚 10mm
    # 材料
    'e_mod': 2.1e11, 'nu': 0.3, 'mu': 0.2,
    # 载荷
    'clamp_pres': 40.0e6,     # Loadstep 1: 预压 40 MPa
    'load_pres':   5.0e6,     # Loadstep 2: 水平推力 5 MPa
    'mesh_size':   0.005,     # 网格 5mm (比 T 形板细)
}

apdl_script = generate_apdl('l_bracket_on_base', params)
print(f"APDL 脚本生成: {len(apdl_script.splitlines())} 行\n")

print("启动 MAPDL...")
mapdl = launch_mapdl(override=True, loglevel="WARNING")
print(f"MAPDL 版本: {mapdl.version}\n")

print("执行 APDL 脚本 (双 loadstep frictional, 预计 15-25 分钟)...")
try:
    output = mapdl.input_strings(apdl_script)
    with open('ansys_output_lbob.log', 'w', encoding='utf-8') as f:
        f.write(output)
    print("✅ APDL 执行完成\n")
except Exception as e:
    print(f"❌ APDL 执行抛出异常: {e}")
    try:
        with open('ansys_output_lbob.log', 'w', encoding='utf-8') as f:
            f.write(mapdl._response)
    except:
        pass

# 单元统计
print("========== 单元统计 ==========")
for et, name in [(1, "SOLID185"), (2, "TARGE170"), (3, "CONTA174_friction"), (4, "CONTA174_bonded")]:
    mapdl.esel('S', 'TYPE', '', et)
    print(f"  Type {et} ({name}): {mapdl.mesh.n_elem} 单元")
mapdl.allsel()

# 求解结果
print("\n========== 求解结果 ==========")
try:
    mapdl.post1()
    
    # Loadstep 1 (仅预压)
    mapdl.set(1, 'LAST')
    stress_ls1 = mapdl.post_processing.nodal_eqv_stress()
    print(f"[LS1 仅预压]")
    print(f"  最大 von Mises: {stress_ls1.max() / 1e6:.3f} MPa")
    print(f"  平均应力:       {stress_ls1.mean() / 1e6:.3f} MPa")
    
    # Loadstep 2 (预压 + 推力)
    mapdl.set(2, 'LAST')
    stress_ls2 = mapdl.post_processing.nodal_eqv_stress()
    import numpy as np
    ux = mapdl.post_processing.nodal_displacement('X')
    uz = mapdl.post_processing.nodal_displacement('Z')
    u_total = np.sqrt(ux**2 + uz**2 + mapdl.post_processing.nodal_displacement('Y')**2)
    print(f"\n[LS2 预压 + 推力]")
    print(f"  最大 von Mises: {stress_ls2.max() / 1e6:.3f} MPa")
    print(f"  平均应力:       {stress_ls2.mean() / 1e6:.3f} MPa")
    print(f"  最大总位移:     {u_total.max() * 1e6:.2f} μm")
    print(f"  最大 X 位移:    {abs(ux).max() * 1e6:.2f} μm  (摩擦顶住 → 应该很小)")
    
except Exception as e:
    print(f"应力查询失败: {e}")

mapdl.exit()
print("\n完成. 把控制台输出和 ansys_output_lbob.log 都发我.")