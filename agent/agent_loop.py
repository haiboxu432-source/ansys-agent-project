"""
Agent 主循环
"""
import sys
import json
from pathlib import Path

# 把项目根加入路径
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from tools.apdl_generator import generate_apdl
from tools.mapdl_executor import MAPDLRunner
from tools.result_parser import extract_results
from tools.visualizer import save_stress_plot, save_displacement_plot
from agent.llm_client import LLMClient
from agent.prompts import SYSTEM_PROMPT
from tools.optimizer import execute_iterate_optimize
from tools.visualizer_3d import save_stress_3d_html
from problems.registry import get_template_or_default, list_templates


CURRENT_PROBLEM = {"type": "plate_with_hole"}
# ⭐ B-Day 演示用: UI 可以通过这个全局变量强制关闭自适应加密
GLOBAL_OVERRIDE = {"no_refine": False}
# ====================================================================
# 工具 Schema:告诉 LLM 有什么工具能用
# ====================================================================
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "run_simulation",
            "description": (
                "运行含孔平板的有限元应力仿真,返回最大 von Mises 应力、"
                "最大位移、应力最大点坐标等结果。"
                "所有参数使用国际单位 SI(米、帕、牛/平米)。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "plate_w": {
                        "type": "number",
                        "description": "板长(米),默认 0.1"
                    },
                    "plate_h": {
                        "type": "number",
                        "description": "板宽(米),默认 0.06"
                    },
                    "plate_t": {
                        "type": "number",
                        "description": "板厚(米),默认 0.005"
                    },
                    "hole_r": {
                        "type": "number",
                        "description": "孔半径(米),默认 0.005,必须小于板宽/2"
                    },
                    "hole_x": {
                        "type": "number",
                        "description": "孔中心 X 坐标(米),范围 hole_r ~ plate_w-hole_r"
                    },
                    "hole_y": {
                        "type": "number",
                        "description": "孔中心 Y 坐标(米),范围 hole_r ~ plate_h-hole_r"
                    },
                    "e_mod": {
                        "type": "number",
                        "description": "弹性模量(帕),钢默认 2.1e11"
                    },
                    "nu": {
                        "type": "number",
                        "description": "泊松比,默认 0.3"
                    },
                    "load_pres": {
                        "type": "number",
                        "description": (
                            "右边等效面压力(帕),负数表示拉力。"
                            "计算方法:-总力 / (plate_h * plate_t),"
                            "默认 -1.667e7(对应 5000N 拉力)"
                        )
                    },
                    "mesh_size": {
                        "type": "number",
                        "description": "全局网格尺寸(米),默认 0.003"
                    }
                },
                "required": []
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "generate_stress_plot",
            "description": (
                "生成最近一次仿真的 von Mises 应力云图 PNG 文件。"
                "前提:必须先调用过 run_simulation 完成求解。"
                "返回保存的文件路径,用户可以在 outputs 目录查看。"
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    
    # ⭐ 新增:位移云图工具
    {
        "type": "function",
        "function": {
            "name": "generate_displacement_plot",
            "description": (
                "生成最近一次仿真的位移云图 PNG 文件。"
                "前提:必须先调用过 run_simulation 完成求解。"
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "iterate_optimize",
            "description": (
                "多轮迭代优化:当用户明确表达'优化'、'迭代'、'让某指标低于/高于某值'、"
                "'调整xx让xx达到xx'、'找最佳参数'等意图时调用。"
                "Agent 会通过二分搜索自动调用 run_simulation 多次,"
                "找到使目标达标的参数值。系统会自动展示迭代收敛曲线。"
                "注意:用户只是问'分析一下'或'看看结果'时不要用这个工具,直接 run_simulation 即可。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "target_metric": {
                        "type": "string",
                        "enum": ["max_stress", "max_displacement"],
                        "description": "要优化的指标: max_stress(最大应力,MPa) 或 max_displacement(最大位移,μm)"
                    },
                    "target_value": {
                        "type": "number",
                        "description": "目标阈值。例:'让应力低于 40 MPa' 则填 40"
                    },
                    "target_direction": {
                        "type": "string",
                        "enum": ["below", "above"],
                        "description": "below(默认)=希望指标小于阈值; above=大于阈值"
                    },
                    # "free_param": {
                    #     "type": "string",
                    #     "enum": ["hole_r", "hole_x", "hole_y", "load_pres"],
                    #     "description": (
                    #         "自由变量: hole_r(孔半径,米); hole_x(孔X坐标,米); "
                    #         "hole_y(孔Y坐标,米); load_pres(载荷压力,帕)"
                    #     )
                    # },
                    "free_param": {
                        "type": "string",
                        "description": (
                            "要优化的自由变量名。不同问题类型的可选参数不同:"
                            "含孔平板可选 hole_r(孔半径)/hole_x/hole_y(孔位置)/load_pres(载荷); "
                            "L型支架可选 arm_v_w(竖直臂宽)/arm_h_w(水平臂高)/thickness(板厚)/load_pres(载荷)。"
                            "根据当前问题类型选择合适的参数。"
                        )
                    },
                    "param_range": {
                        "type": "array",
                        "items": {"type": "number"},
                        "minItems": 2,
                        "maxItems": 2,
                        "description": "扫描范围 [lower, upper], SI 单位。可选, 不填用默认值"
                    },
                    "max_iter": {
                        "type": "integer",
                        "description": "最大迭代次数, 默认 6"
                    }
                },
                "required": ["target_metric", "target_value", "free_param"]
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "generate_stress_3d_plot",
            "description": (
                "生成可在浏览器中旋转/缩放的 3D 交互式应力云图(HTML 格式)。"
                "当用户说'3D 图'、'立体图'、'旋转看看'、'交互模型'、'3D 应力'等表达时调用。"
                "前提:必须先调用过 run_simulation 完成求解。"
                "注意:这个工具和 generate_stress_plot(生成静态 PNG)是不同的,"
                "看到'3D'或'交互'相关词才用这个,否则用 generate_stress_plot。"
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },

    {
        "type": "function",
        "function": {
            "name": "select_problem_type",
            "description": (
                "选择要仿真的工程问题类型。当用户描述的对象明显不是'含孔平板'时调用,"
                "比如用户提到'L型支架'、'阶梯轴'、'其他零件'等。"
                "如果用户只是说'板'、'平板'、'带孔的板',不需要调用这个工具(默认就是含孔平板)。"
                "调用前可以先查看有哪些可用的问题类型。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "problem_type": {
                        "type": "string",
                        "description": "问题类型的名称, 必须是已注册的类型之一"
                    }
                },
                "required": ["problem_type"]
            }
        }
    }
]


# ====================================================================
# 工具实际执行函数:从 LLM 拿到参数后,真正干活的地方
# ====================================================================

# 默认参数(LLM 没指定时填这些)
DEFAULT_PARAMS = {
    "plate_w": 0.1, "plate_h": 0.06, "plate_t": 0.005,
    "hole_r": 0.005, "hole_x": 0.05, "hole_y": 0.03,
    "e_mod": 2.1e11, "nu": 0.3,
    "load_pres": -1.667e7, "mesh_size": 0.003,
}


def execute_run_simulation(args: dict, runner: MAPDLRunner) -> dict:
    """
    LLM 调用 run_simulation 时,实际执行的代码
    
    Parameters
    ----------
    args : dict
        LLM 传来的参数(可能不全)
    runner : MAPDLRunner
        共享的 MAPDL 实例(避免每次都重启 ANSYS)
    """
    # 合并 LLM 传来的参数和默认参数(LLM 没传的部分用默认值)
    # params = {**DEFAULT_PARAMS, **args}
    
    # # 1. 生成 APDL
    # apdl_script = generate_apdl("plate_with_hole", params)
    
    # # 2. 求解
    # run_result = runner.run_script(apdl_script)
    # problem_type = args.pop("problem_type", None)
    # ⭐ B-Day 演示用: 如果 UI 设置了强制关闭加密, 注入 _no_refine

    problem_type = args.pop("problem_type", None) or CURRENT_PROBLEM["type"]
    template = get_template_or_default(problem_type)

    # 用模板的默认参数 + 用户参数合并 (替代原来写死的 DEFAULT_PARAMS)
    params = template.merge_params(args)
    if GLOBAL_OVERRIDE.get("no_refine"):
        params["_no_refine"] = True
    # ⭐ 阶段 B 新增: 注入局部加密命令 (B-Day 1 总是注入空串)
    from tools.apdl_generator import build_refinement_commands
    if hasattr(template, "get_refinement_zones"):
        zones = template.get_refinement_zones(params)
    else:
        zones = []
    params["refinement_commands"] = build_refinement_commands(zones)

    auto_actions = []
    for z in zones:
        if z["type"] == "hole":
            x_mm = z["center"][0] * 1000
            y_mm = z["center"][1] * 1000
            target_mm = z["radius"] / z.get("ratio", 3.0) * 1000
            auto_actions.append({
                "type": "mesh_refinement_hole",
                "feature_id": "F01",
                "description": f"孔 ({x_mm:.0f}, {y_mm:.0f}) mm 周围启用局部加密",
                "target_size_mm": round(target_mm, 2),
                "reason": "F01 圆孔应力集中: 加密以使 Kt 收敛到 Howland 有限宽修正理论值",
            })
        elif z["type"] == "corner":
            x = z["center"][0] * 1000
            y_or_z = z["center"][1] * 1000
            axes = z.get("axes", ["X", "Y"])
            local_size_mm = z["local_size"] * 1000
            auto_actions.append({
                "type": "mesh_refinement_corner",
                "feature_id": "F02",
                "description": f"拐角 ({axes[0]}={x:.1f}, {axes[1]}={y_or_z:.1f}) mm 周围启用局部加密",
                "target_size_mm": round(local_size_mm, 2),
                "reason": "F02 几何拐角应力奇异: 加密以揭示奇异性, 帮助用户判断是否需要加圆角",
            })
    # 用模板生成 APDL (替代原来写死的 "plate_with_hole")
    apdl_script = template.generate_apdl(params)

    run_result = runner.run_script(apdl_script)
    if run_result["status"] != "ok":
        return {"status": "error", "message": run_result["message"]}
    
    # 3. 提取结果
    results = extract_results(runner.get_mapdl())

    try:
        from knowledge.case_db import CaseDB
        CaseDB.instance().save_case(
            params=params,
            max_stress=results["max_von_mises_mpa"],
            max_displacement=results["max_displacement_um"],
            stress_location=(
                f"({round(results['max_stress_location']['x'] * 1000, 1)}, "
                f"{round(results['max_stress_location']['y'] * 1000, 1)}) mm"
            ),
        )
    except Exception as e:
        print(f"[案例库] 入库失败(不影响仿真): {e}")

    features_detected = []
    if hasattr(template, "detect_features"):
        try:
            features_detected = template.detect_features(params, results)
        except Exception as e:
            print(f"[特征识别] detect_features 失败(不影响仿真): {e}")

    
    return {
        "status": "ok",
        "max_von_mises_mpa": round(results["max_von_mises_mpa"], 2),
        "max_displacement_um": round(results["max_displacement_um"], 2),
        "stress_max_location_mm": {
            "x": round(results["max_stress_location"]["x"] * 1000, 2),
            "y": round(results["max_stress_location"]["y"] * 1000, 2),
        },
        "n_nodes": run_result["n_nodes"],
        "params_used": params,
        "features_detected": features_detected,
        "auto_actions": auto_actions,    # ⭐ 新增
    }




# ⭐ 新增:生成应力云图
def execute_generate_stress_plot(args: dict, runner: MAPDLRunner) -> dict:
    """生成最近一次仿真的应力云图"""
    return save_stress_plot(runner.get_mapdl())


# ⭐ 新增:生成位移云图
def execute_generate_displacement_plot(args: dict, runner: MAPDLRunner) -> dict:
    """生成最近一次仿真的位移云图"""
    return save_displacement_plot(runner.get_mapdl())

def execute_generate_stress_3d_plot(args: dict, runner: MAPDLRunner) -> dict:
    """生成最近一次仿真的 3D 交互式应力云图(HTML)"""
    return save_stress_3d_html(runner.get_mapdl())

def execute_select_problem_type(args: dict, runner: MAPDLRunner) -> dict:
    """切换当前问题类型"""
    requested = args.get("problem_type", "")
    available = [t["name"] for t in list_templates()]

    if requested not in available:
        return {
            "status": "error",
            "message": f"未知问题类型 '{requested}'。可用类型: {available}",
            "available_types": list_templates(),
        }

    CURRENT_PROBLEM["type"] = requested
    template = get_template_or_default(requested)
    return {
        "status": "ok",
        "selected": requested,
        "display_name": template.display_name,
        "description": template.description,
        "default_params": template.default_params(),
        "message": f"已切换到问题类型: {template.display_name}",
    }
# 更新 dispatcher,加两个条目
TOOL_DISPATCHER = {
    "run_simulation": execute_run_simulation,
    "generate_stress_plot": execute_generate_stress_plot,           # ⭐ 新增
    "generate_displacement_plot": execute_generate_displacement_plot,  # ⭐ 新增
    "iterate_optimize": execute_iterate_optimize,
    "generate_stress_3d_plot": execute_generate_stress_3d_plot, 
    "select_problem_type": execute_select_problem_type,
}
class SimulationAgent:
    """仿真 Agent,用 LLM 驱动工具完成任务"""
    
    def __init__(self):
        print("初始化 Agent...")
        self.llm = LLMClient()
        self.runner = MAPDLRunner()
        print("Agent 就绪\n")
    
    def run(self, user_query: str, max_steps: int = 10, verbose: bool = True):
        """
        处理一个用户请求,返回最终回答
        
        Parameters
        ----------
        user_query : str
            用户的自然语言问题
        max_steps : int
            最大循环轮数(防死循环)
        verbose : bool
            是否打印中间步骤
        """
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_query},
        ]
        
        for step in range(1, max_steps + 1):
            if verbose:
                print(f"━━━ Round {step} ━━━")
            
            # LLM 思考
            response_msg = self.llm.chat(messages, tools=TOOLS_SCHEMA)
            
            # 把 LLM 的回答(可能含 tool_calls)加进历史
            # 注意:必须用 model_dump() 或手动构造,不能直接传对象
            messages.append({
                "role": "assistant",
                "content": response_msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        }
                    }
                    for tc in (response_msg.tool_calls or [])
                ] if response_msg.tool_calls else None,
            })
            # 如果 tool_calls 是 None,删掉这个键(API 不接受 None)
            if messages[-1]["tool_calls"] is None:
                del messages[-1]["tool_calls"]
            
            # 情况 1:LLM 想调用工具
            if response_msg.tool_calls:
                for tc in response_msg.tool_calls:
                    tool_name = tc.function.name
                    tool_args = json.loads(tc.function.arguments)
                    
                    if verbose:
                        print(f"[调用] {tool_name}({tool_args})")
                    
                    # 派发到对应执行函数
                    if tool_name in TOOL_DISPATCHER:
                        result = TOOL_DISPATCHER[tool_name](tool_args, self.runner)
                    else:
                        result = {"error": f"未知工具: {tool_name}"}
                    
                    if verbose:
                        print(f"[结果] {result}\n")
                    
                    # 把工具结果发回 LLM
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    })
            
            # 情况 2:LLM 直接给出最终回答
            else:
                if verbose:
                    print(f"[最终回答]\n{response_msg.content}\n")
                return response_msg.content
        
        return "达到最大轮数限制,任务未完成。"
    
    def close(self):
        """关闭 ANSYS 实例"""
        self.runner.close()


# ====================================================================
# 入口
# ====================================================================
if __name__ == "__main__":
    agent = SimulationAgent()
    
    # try:
    #     # 测试 1:简单分析
    #     print("\n" + "=" * 60)
    #     print("测试 1: 简单应力分析请求")
    #     print("=" * 60)
    #     answer = agent.run("帮我分析一下这块板的最大应力")
        
    #     print("\n" + "=" * 60)
    #     print("Agent 最终回答:")
    #     print("=" * 60)
    #     print(answer)
    test_queries = [
        "帮我分析一下这块板的最大应力",
        "如果把孔挪到坐标 (30, 30) mm 处,应力会怎么变?",
        "孔半径改成 8 mm 看看",
        "如果拉力加倍到 10000 N,应力多大?",
        "孔放在 (80, 50) mm 行不行?",
    ]
    
    try:
        for i, query in enumerate(test_queries, 1):
            print(f"\n{'=' * 60}")
            print(f"测试 {i}: {query}")
            print('=' * 60)
            try:
                answer = agent.run(query)
                print(f"\n💬 最终回答:\n{answer}")
            except Exception as e:
                print(f"❌ 测试 {i} 出错: {e}")
            
            # 防止 API 限流
            import time
            time.sleep(2)
    
    finally:
        agent.close()