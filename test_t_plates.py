"""
阶段 A: t_plates.apdl 单独验证 v3
新增: 抓 MAPDL 全部输出 + 显示单元统计 + 显示 CNCHECK 结果
"""
from ansys.mapdl.core import launch_mapdl
from tools.apdl_generator import generate_apdl

params = {
    'plate_h_l': 0.10, 'plate_h_w': 0.06, 'plate_h_t': 0.005,
    'plate_v_l': 0.06, 'plate_v_t': 0.005, 'plate_v_h': 0.04,
    'e_mod': 2.1e11, 'nu': 0.3, 'mu': 0.2,
    'load_pres': 5.0e6,
    'mesh_size': 0.008,
}

apdl_script = generate_apdl('t_plates', params)
print(f"APDL 脚本生成: {len(apdl_script.splitlines())} 行\n")

# 启动 MAPDL, 用 WARNING 级别 (能看到信息)
print("启动 MAPDL...")
mapdl = launch_mapdl(override=True, loglevel="WARNING")
print(f"MAPDL 版本: {mapdl.version}\n")

# 执行 APDL, 捕获全部输出到 log 文件
print("执行 APDL 脚本 (frictional 求解, 预计 5-10 分钟)...")
print("注: 全部 ANSYS 输出会保存到 ansys_output.log")

try:
    output = mapdl.input_strings(apdl_script)
    # 保存全部输出
    with open('ansys_output.log', 'w', encoding='utf-8') as f:
        f.write(output)
    print("✅ APDL 执行完成\n")
except Exception as e:
    print(f"❌ APDL 执行抛出异常: {e}")
    # 即使抛异常, 也尝试看部分输出
    try:
        output = mapdl._response
        with open('ansys_output.log', 'w', encoding='utf-8') as f:
            f.write(output)
        print("已保存部分输出到 ansys_output.log")
    except:
        pass

# === 关键诊断: 检查接触对 ===
print("\n========== 诊断: 接触对建立情况 ==========")

try:
    n_target = int(mapdl.get_value('ELEM', 0, 'COUNT', 'TYPE', 2))
    print(f"TARGE170 单元数: {n_target}")
except:
    mapdl.esel('S', 'TYPE', '', 2)
    n_target = mapdl.mesh.n_elem
    print(f"TARGE170 单元数 (备用查询): {n_target}")

try:
    mapdl.esel('S', 'TYPE', '', 3)
    n_contact = mapdl.mesh.n_elem
    print(f"CONTA174 单元数: {n_contact}")
except Exception as e:
    print(f"CONTA174 查询失败: {e}")

mapdl.allsel()

# === 应力结果 (如果求解成功) ===
print("\n========== 求解结果 ==========")
try:
    mapdl.post1()
    mapdl.set('LAST')
    stress = mapdl.post_processing.nodal_eqv_stress()
    print(f"节点数: {len(stress)}")
    print(f"最大 von Mises 应力: {stress.max() / 1e6:.3f} MPa")
    print(f"最小 von Mises 应力: {stress.min() / 1e6:.3f} MPa")
    print(f"平均应力:           {stress.mean() / 1e6:.3f} MPa")
except Exception as e:
    print(f"应力查询失败: {e}")
    print("(求解可能没成功, 看 ansys_output.log 找 CNCHECK 那段)")

mapdl.exit()
print("\n完成. 请把 ansys_output.log 文件发我.")