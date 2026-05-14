"""
多轮迭代优化工具 (Day 7 核心 2)

LLM 通过 function call 触发, 内部自动:
  for step in range(max_iter):
      跑仿真 → 检查目标 → 没达标就改参数继续 → 再跑

返回收敛历史, 供 Web UI 画迭代曲线。

策略说明:
  - 朴素二分搜索: 先在 [lower, upper] 两端各跑一次,
    再不断取"离目标最近两点的中点"逼近目标。
  - 这不是最优算法, 但是稳定、收敛快(通常 4-6 次内达标)、
    容易在答辩时解释。
"""
from typing import Dict, List, Any


# ============================================================
# 自由变量的默认扫描范围 (SI 单位)
# 当 LLM 没指定 param_range 时使用这些保底范围
# ============================================================
# DEFAULT_PARAM_RANGES = {
#     "hole_r":    (0.002,  0.015),   # 2 - 15 mm
#     "hole_x":    (0.015,  0.085),   # 15 - 85 mm (留出边界余量)
#     "hole_y":    (0.012,  0.048),   # 12 - 48 mm
#     "load_pres": (-3.0e7, -5.0e6),  # -30 ~ -5 MPa 等效压力
# }
# ⭐ Day 5: 不再写死参数范围, 改为从当前问题类型的模板动态获取
def _get_param_ranges() -> dict:
    """
    从当前选中的问题类型, 取出它的可优化参数及范围。
    含孔板 → hole_r/hole_x/...
    L型支架 → arm_v_w/thickness/...
    """
    from agent.agent_loop import CURRENT_PROBLEM
    from problems.registry import get_template_or_default

    template = get_template_or_default(CURRENT_PROBLEM["type"])
    return template.optimizable_params()

# target_metric (LLM-friendly) → run_simulation 返回值 key 的映射
_METRIC_KEY_MAP = {
    "max_stress":       "max_von_mises_mpa",
    "max_displacement": "max_displacement_um",
}


def execute_iterate_optimize(args: dict, runner) -> dict:
    """
    多轮迭代优化的实际执行函数。

    args (LLM 提供):
        target_metric:    "max_stress" 或 "max_displacement"
        target_value:     目标阈值 (max_stress 单位 MPa, max_displacement 单位 μm)
        target_direction: "below" (默认) / "above"
        free_param:       自由变量名 (hole_r/hole_x/hole_y/load_pres)
        param_range:      [lower, upper] 扫描范围, SI 单位 (可选)
        max_iter:         最大迭代次数, 默认 6

    返回:
        {
            "status":           "ok" / "not_converged" / "error",
            "n_iter":           实际迭代次数,
            "best_param_value": 最优参数值,
            "best_metric":      最优指标值,
            "log":              [{"step": 1, "param_value": 0.005, "max_stress": 56.88, ...}, ...]
        }
    """
    # 延迟导入, 避免循环引用 (agent_loop -> optimizer -> agent_loop)
    from agent.agent_loop import execute_run_simulation

    # --------- 1. 解析参数 ---------
    target_metric    = args.get("target_metric", "max_stress")
    target_value     = float(args["target_value"])
    target_direction = args.get("target_direction", "below")
    free_param       = args.get("free_param", "hole_r")
    max_iter         = int(args.get("max_iter", 6))

    # if free_param not in DEFAULT_PARAM_RANGES:
    #     return {
    #         "status": "error",
    #         "message": f"不支持的自由变量: {free_param}. 支持: {list(DEFAULT_PARAM_RANGES.keys())}",
    #         "log": [],
    #     }

    # pr = args.get("param_range")
    # if not pr or len(pr) != 2 or pr[0] >= pr[1]:
    #     pr = list(DEFAULT_PARAM_RANGES[free_param])
    # lower, upper = pr
    # ⭐ Day 5: 动态获取当前问题类型的可优化参数
    param_ranges = _get_param_ranges()

    if free_param not in param_ranges:
        return {
            "status": "error",
            "message": (
                f"当前问题类型不支持优化参数 '{free_param}'。"
                f"可优化参数: {list(param_ranges.keys())}"
            ),
            "log": [],
        }

    pr = args.get("param_range")
    if not pr or len(pr) != 2 or pr[0] >= pr[1]:
        pr = list(param_ranges[free_param])
    lower, upper = pr

    sim_metric_key = _METRIC_KEY_MAP.get(target_metric, target_metric)

    log: List[Dict[str, Any]] = []

    print(f"\n{'='*60}")
    print(f"[iterate_optimize] 开始优化")
    print(f"  目标: {target_metric} {target_direction} {target_value}")
    print(f"  自由变量: {free_param} 范围 [{lower}, {upper}]")
    print(f"  最大迭代: {max_iter}")
    print(f"{'='*60}\n")

    # --------- 2. 先在 [lower, upper] 两端各跑一次 ---------
    for step, p_val in enumerate([lower, upper], start=1):
        entry = _run_one_step(
            step, free_param, p_val,
            target_metric, sim_metric_key, target_value, target_direction,
            runner, execute_run_simulation,
        )
        if entry is None:
            return _wrap("error", log, target_metric, "仿真调用失败")
        log.append(entry)
        if entry["passed"]:
            return _wrap("ok", log, target_metric)

    # --------- 3. 二分逼近 ---------
    for step in range(3, max_iter + 1):
        new_param = _next_param(log, target_metric, target_direction)
        entry = _run_one_step(
            step, free_param, new_param,
            target_metric, sim_metric_key, target_value, target_direction,
            runner, execute_run_simulation,
        )
        if entry is None:
            break
        log.append(entry)
        if entry["passed"]:
            return _wrap("ok", log, target_metric)

    return _wrap("not_converged", log, target_metric)


# ============================================================
# 内部小工具
# ============================================================
def _run_one_step(step, free_param, param_value,
                  target_metric, sim_metric_key,
                  target_value, target_direction,
                  runner, execute_run_simulation):
    """跑一次仿真并组装一条日志"""
    sim_args = {free_param: param_value}
    print(f"  [迭代 {step}] {free_param}={param_value:.6g} ...", end=" ", flush=True)

    try:
        result = execute_run_simulation(sim_args, runner)
    except Exception as e:
        print(f"❌ 异常 {e}")
        return None

    if result.get("status") != "ok":
        print(f"❌ {result.get('message', 'unknown error')}")
        return None

    metric_val = result.get(sim_metric_key)
    if metric_val is None:
        print(f"❌ 返回值里没有 {sim_metric_key}")
        return None

    passed = _check_passed(metric_val, target_value, target_direction)
    print(f"→ {target_metric}={metric_val:.2f} {'✅ 达标' if passed else ''}")

    return {
        "step":         step,
        "param_name":   free_param,
        "param_value":  round(param_value, 6),
        target_metric:  round(metric_val, 2),  # 注意:用 target_metric 当 key 名
        "target":       target_value,
        "passed":       passed,
    }


def _check_passed(value, target, direction):
    if direction == "below":
        return value < target
    if direction == "above":
        return value > target
    return False


# def _next_param(log, target_metric, target_direction):
#     """取'离目标最近两个点'的中点 (朴素二分变体)"""
#     sign = 1 if target_direction == "below" else -1
#     sorted_log = sorted(log, key=lambda x: sign * x[target_metric])
#     return (sorted_log[0]["param_value"] + sorted_log[1]["param_value"]) / 2

def _next_param(log, target_metric, target_direction):
    """取'离目标最近两个点'的中点 (朴素二分变体, 带去重)"""
    sign = 1 if target_direction == "below" else -1
    sorted_log = sorted(log, key=lambda x: sign * x[target_metric])
    tried = {round(e["param_value"], 6) for e in log}

    # 优先用最优两个点的中点; 如果重复, 往后挪一位
    for i in range(len(sorted_log) - 1):
        candidate = (sorted_log[0]["param_value"] + sorted_log[i + 1]["param_value"]) / 2
        if round(candidate, 6) not in tried:
            return candidate

    # 实在都试过了 (理论上不会到这), 在最优点附近随机扰动 5%
    return sorted_log[0]["param_value"] * 1.05


def _wrap(status, log, target_metric, message=None):
    if not log:
        return {"status": status, "message": message or "no iterations", "log": []}
    best = min(log, key=lambda x: x[target_metric]) if log else None
    out = {
        "status":           status,
        "n_iter":           len(log),
        "best_param_value": best["param_value"] if best else None,
        "best_metric":      best[target_metric] if best else None,
        "log":              log,
    }
    if message:
        out["message"] = message
    return out
