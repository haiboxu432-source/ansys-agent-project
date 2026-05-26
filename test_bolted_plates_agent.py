"""
阶段 D 验证: 通过 SimulationAgent 跑 bolted_plates
"""
from agent.agent_loop import SimulationAgent, execute_run_simulation, CURRENT_PROBLEM

agent = SimulationAgent()

# 测试 1: 默认参数 (预期: max 应力 ~1432 MPa, 滑移 ~53 μm, 与 v5 一致)
print("=" * 50)
print("测试 1: bolted_plates 默认值")
print("=" * 50)
CURRENT_PROBLEM["type"] = "bolted_plates"
print(execute_run_simulation({}, agent.runner))

# 测试 2: 加大预紧到 30 kN (预期: 滑移降到 < 10 μm)
print("\n" + "=" * 50)
print("测试 2: 预紧力加大到 30 kN")
print("=" * 50)
print(execute_run_simulation({"preload": 30000.0}, agent.runner))

agent.close()
