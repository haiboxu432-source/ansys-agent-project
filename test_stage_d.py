"""
阶段 D 验证: 两个新场景都通过 SimulationAgent 接口跑一遍
"""
from agent.agent_loop import SimulationAgent, execute_run_simulation, CURRENT_PROBLEM

agent = SimulationAgent()

# 测试 1: t_plates 默认值 (预期: 5.2 MPa, 与阶段 B 一致)
print("=" * 50)
print("测试 1: t_plates 默认值")
print("=" * 50)
CURRENT_PROBLEM["type"] = "t_plates"
print(execute_run_simulation({}, agent.runner))

# 测试 2: l_bracket_on_base 默认值 (预期: 360 MPa, 与阶段 C 一致)
print("\n" + "=" * 50)
print("测试 2: l_bracket_on_base 默认值")
print("=" * 50)
CURRENT_PROBLEM["type"] = "l_bracket_on_base"
print(execute_run_simulation({}, agent.runner))

# 测试 3: l_bracket_on_base 加大竖直臂 (预期: 应力下降, 因为 W 变大)
print("\n" + "=" * 50)
print("测试 3: l_bracket_on_base, arm_v_w=0.03 (从 20mm 到 30mm)")
print("=" * 50)
print(execute_run_simulation({"arm_v_w": 0.03}, agent.runner))

agent.close()