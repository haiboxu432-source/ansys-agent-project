"""
阶段 B: 通过 SimulationAgent 走标准接口跑 t_plates
验证 Python 模板 + registry 注册都正确
"""
from agent.agent_loop import SimulationAgent, execute_run_simulation, CURRENT_PROBLEM

agent = SimulationAgent()

# 切到 t_plates 问题类型
CURRENT_PROBLEM["type"] = "t_plates"

# 用默认参数跑
# result = execute_run_simulation({}, agent.runner)
result = execute_run_simulation({"plate_v_h": 0.06}, agent.runner)
print("=" * 50)
print("阶段 B 验证结果:")
print("=" * 50)
print(result)

agent.close()