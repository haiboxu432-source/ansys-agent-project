"""
============================================================
CAD 仿真子进程入口 (cad/_run_subprocess.py)
============================================================

为什么要这个文件:
  Streamlit 的回调运行在工作线程, 而 gmsh.initialize() 和
  launch_mapdl() 都要在主线程注册信号处理器, 在工作线程会报
  'signal only works in main thread'。

解法:
  由 agent 用 subprocess 在"独立进程"里运行本脚本。独立进程有自己的
  主线程, 信号注册不受限 —— 等价于你在命令行 `python -m cad.step_pipeline`
  能跑通的那种环境。结果通过 JSON 文件回传给 agent。

用法 (agent 内部调用, 无需手动运行):
  python -m cad._run_subprocess <step_path> <load_n> <result_json_path>
"""
import sys
import os
import json


def main():
    if len(sys.argv) < 4:
        print("用法: python -m cad._run_subprocess <step_path> <load_n> <result_json>")
        sys.exit(2)

    step_path = sys.argv[1]
    load_n = float(sys.argv[2])
    result_json = sys.argv[3]

    # 确保能 import 到 cad 包 (项目根目录在 sys.path)
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    if root not in sys.path:
        sys.path.insert(0, root)

    result = {"status": "error", "message": "未知错误"}
    try:
        # 在子进程主线程里, 自启动 mapdl 跑完整流程 (和命令行一样)
        # 用错开的端口(50055), 避免与主进程常驻的 MAPDL 实例(默认50052)冲突
        from cad.step_pipeline import run_step_simulation
        result = run_step_simulation(step_path, load_n=load_n, make_plot=True, port=50055)
    except Exception as e:
        import traceback
        result = {
            "status": "error",
            "message": f"{type(e).__name__}: {e}",
            "traceback": traceback.format_exc(),
        }

    # 结果写 JSON 回传 (剔除不可序列化的对象, 以防万一)
    for k in ("grid", "nodal_eqv"):
        result.pop(k, None)
    try:
        with open(result_json, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    except Exception as e:
        # 兜底: 至少写个错误
        with open(result_json, "w", encoding="utf-8") as f:
            json.dump({"status": "error", "message": f"结果序列化失败: {e}"},
                      f, ensure_ascii=False)


if __name__ == "__main__":
    main()
