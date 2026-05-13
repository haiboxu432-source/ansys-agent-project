"""
集成测试:验证三个工具函数串起来能正常工作

测试场景: 跑基线参数,确认结果和 Day 3 GUI 基线一致
"""
import sys
from pathlib import Path

# 把项目根目录加入 sys.path,方便 import
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from tools.apdl_generator import generate_apdl
from tools.mapdl_executor import MAPDLRunner
from tools.result_parser import extract_results


# 基线参数(对应 Day 3 GUI 跑出的 56.9 MPa)
BASELINE_PARAMS = {
    "plate_w": 0.1, "plate_h": 0.06, "plate_t": 0.005,
    "hole_r": 0.005, "hole_x": 0.05, "hole_y": 0.03,
    "e_mod": 2.1e11, "nu": 0.3,
    "load_pres": -1.667e7, "mesh_size": 0.003,
}

BASELINE_SEQV_MPA = 56.9   # Day 3 GUI 标准答案


def test_baseline_reproduction():
    """三件套串联测试"""
    print("=" * 60)
    print("集成测试: 工具链复现 Day 3 基线")
    print("=" * 60)
    
    # 1. 生成 APDL
    print("\n[1/3] 生成 APDL 脚本...")
    apdl_script = generate_apdl("plate_with_hole", BASELINE_PARAMS)
    print(f"     生成 {len(apdl_script.splitlines())} 行 APDL 命令")
    
    # 2. 执行求解
    print("\n[2/3] 启动 MAPDL 并求解...")
    runner = MAPDLRunner()
    run_result = runner.run_script(apdl_script)
    print(f"     状态: {run_result['status']}")
    print(f"     节点数: {run_result['n_nodes']}")
    
    if run_result["status"] != "ok":
        print(f"     ❌ 求解失败: {run_result['message']}")
        runner.close()
        return
    
    # 3. 提取结果
    print("\n[3/3] 提取结果...")
    results = extract_results(runner.get_mapdl())
    
    # --- 输出 ---
    print("\n" + "=" * 60)
    print("结果摘要:")
    print("=" * 60)
    print(f"最大 von Mises 应力: {results['max_von_mises_mpa']:.2f} MPa")
    print(f"最大位移:            {results['max_displacement_um']:.2f} μm")
    print(f"应力最大节点编号:    {results['max_stress_node']}")
    print(f"应力最大节点坐标:    ({results['max_stress_location']['x']:.4f}, "
          f"{results['max_stress_location']['y']:.4f})")
    
    # --- 与基线对比 ---
    error_pct = abs(
        results['max_von_mises_mpa'] - BASELINE_SEQV_MPA
    ) / BASELINE_SEQV_MPA * 100
    print(f"\n基线值: {BASELINE_SEQV_MPA} MPa")
    print(f"误差:   {error_pct:.2f}%")
    
    if error_pct < 5:
        print("\n✅ 测试通过!工具链正确复现 GUI 基线。")
    else:
        print("\n❌ 测试失败!与基线偏差过大。")
    
    # --- 清理 ---
    runner.close()


if __name__ == "__main__":
    test_baseline_reproduction()