"""
Agent 核心调用接口 (Web UI 用)

设计:
  - 不重写 Day 5 的主循环逻辑, 直接复用 agent_loop.py 里的:
    * TOOLS_SCHEMA (工具定义)
    * TOOL_DISPATCHER (工具调度表)
    * SimulationAgent 已经初始化好的 LLMClient + MAPDLRunner
  - 在外面加一层 AgentSession, 负责:
    * 跨 chat() 调用维护 messages 历史 (Web 聊天需要)
    * 抓取工具返回里的图片路径 (供 UI 在右侧显示)
"""
import json
import sys
from pathlib import Path
from typing import Dict, Any, Tuple

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from agent.agent_loop import (
    SimulationAgent,
    TOOLS_SCHEMA,
    TOOL_DISPATCHER,
)
from agent.prompts import SYSTEM_PROMPT


class AgentSession:
    """一次 Web 对话 = 一个 AgentSession 实例"""

    def __init__(self):
        # 复用 Day 5 的 SimulationAgent (会启动 MAPDL + LLM)
        self.agent = SimulationAgent()
        # 跨 chat() 调用保留的消息历史
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        # 本轮工具调用产生的输出 (PNG 路径等)
        self.last_outputs: Dict[str, Any] = {}

    def chat(self, user_input: str, max_steps: int = 10) -> Tuple[str, Dict[str, Any]]:
        """
        发送一条用户消息, 返回 (assistant 文本, 输出附件)

        附件 dict 结构:
            {
                "stress_png": "outputs/stress_xxx.png" or None,
                "displacement_png": "outputs/disp_xxx.png" or None,
                "stress_3d_html": "outputs/3d/xxx.html" or None,
                "iteration_log": [...] or None,
            }
        """

        try:
            from knowledge.case_db import CaseDB
            CaseDB.instance().current_user_query = user_input
        except Exception:
            pass

        self.messages.append({"role": "user", "content": user_input})
        self.last_outputs = {}  # 每轮重置

        for step in range(1, max_steps + 1):
            # 复用 SimulationAgent 内部的 LLMClient
            response_msg = self.agent.llm.chat(self.messages, tools=TOOLS_SCHEMA)

            # 追加 assistant 消息 (照搬 agent_loop.py 的处理方式)
            assistant_msg = {
                "role": "assistant",
                "content": response_msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in (response_msg.tool_calls or [])
                ] if response_msg.tool_calls else None,
            }
            if assistant_msg["tool_calls"] is None:
                del assistant_msg["tool_calls"]
            self.messages.append(assistant_msg)

            # 情况 1: LLM 想调用工具
            if response_msg.tool_calls:
                for tc in response_msg.tool_calls:
                    tool_name = tc.function.name
                    tool_args = json.loads(tc.function.arguments)

                    if tool_name in TOOL_DISPATCHER:
                        # 复用 Day 5 的 dispatcher, 共享同一个 MAPDLRunner
                        result = TOOL_DISPATCHER[tool_name](
                            tool_args, self.agent.runner
                        )
                    else:
                        result = {"status": "error", "message": f"未知工具: {tool_name}"}

                    # 抓取图片/HTML 路径供 UI 显示
                    self._capture_outputs(tool_name, result)

                    # 把工具结果发回 LLM
                    self.messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    })
            else:
                # 情况 2: LLM 给出最终回答, 结束本轮
                return response_msg.content or "", self.last_outputs

        return "达到最大轮数限制,任务未完成。", self.last_outputs

    # def _capture_outputs(self, tool_name: str, result: dict):
    #     """从工具返回里抽取文件路径, 塞进 last_outputs 供 UI 显示"""
    #     if not isinstance(result, dict) or result.get("status") != "ok":
    #         return

    #     # 兼容多种可能的 key 名 (path / file / filepath / file_path)
    #     def _get_path(d):
    #         for k in ("path", "file", "filepath", "file_path", "saved_to"):
    #             if k in d:
    #                 return d[k]
    #         return None

    #     if tool_name == "generate_stress_plot":
    #         p = _get_path(result)
    #         if p:
    #             self.last_outputs["stress_png"] = str(p)

    #     elif tool_name == "generate_displacement_plot":
    #         p = _get_path(result)
    #         if p:
    #             self.last_outputs["displacement_png"] = str(p)

    #     # 给 Day 7 后续要加的工具预留接口
    #     elif tool_name == "generate_stress_3d_plot":
    #         p = _get_path(result)
    #         if p:
    #             self.last_outputs["stress_3d_html"] = str(p)

    #     elif tool_name == "iterate_optimize":
    #         if "log" in result:
    #             self.last_outputs["iteration_log"] = result["log"]
    def _capture_outputs(self, tool_name: str, result: dict):
        """从工具返回里抽取文件路径, 塞进 last_outputs 供 UI 显示"""
        if not isinstance(result, dict):
            return

        # ⭐ 特殊情况: iterate_optimize 即使 not_converged 也要保留 log
        # (没达标的迭代过程对用户/答辩同样有价值)
        if tool_name == "iterate_optimize":
            if "log" in result and result["log"]:
                self.last_outputs["iteration_log"] = result["log"]
            return

        # 其他工具要求 status == "ok"
        if result.get("status") != "ok":
            return
        
        # ⭐ CAD 仿真结果: 复用规则件的图片/3D 标签页显示
        if result.get("is_cad"):
            if result.get("stress_png"):
                self.last_outputs["stress_png"] = str(result["stress_png"])
            if result.get("stress_html"):
                self.last_outputs["stress_3d_html"] = str(result["stress_html"])
            return
        
        # 兼容多种 key 名
        def _get_path(d):
            for k in ("path", "file", "filepath", "file_path", "saved_to"):
                if k in d:
                    return d[k]
            return None

        if tool_name == "generate_stress_plot":
            p = _get_path(result)
            if p:
                self.last_outputs["stress_png"] = str(p)

        elif tool_name == "generate_displacement_plot":
            p = _get_path(result)
            if p:
                self.last_outputs["displacement_png"] = str(p)

        elif tool_name == "generate_stress_3d_plot":
            p = _get_path(result)
            if p:
                self.last_outputs["stress_3d_html"] = str(p)

    def reset(self):
        """清空对话历史, 但保留 MAPDLRunner (不要重启 ANSYS)"""
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.last_outputs = {}

    def close(self):
        """关闭 ANSYS 实例"""
        self.agent.close()


# ===== 单元自测 (可选, 跑 python -m agent.core 验证) =====
if __name__ == "__main__":
    session = AgentSession()
    try:
        reply, outputs = session.chat("帮我分析一下这块板的最大应力")
        print("=" * 60)
        print("回复:", reply)
        print("=" * 60)
        print("附件:", outputs)
    finally:
        session.close()
