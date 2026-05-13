"""
ANSYS Agent 交互式入口

使用方法:
    python main.py

输入 'exit' 或 'quit' 或 '退出' 退出程序
"""
import sys
from pathlib import Path

# 把项目根目录加入 Python 搜索路径(确保 import 能找到 agent 包)
ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from agent.agent_loop import SimulationAgent


def print_banner():
    """打印欢迎横幅"""
    print("=" * 60)
    print("  ANSYS Agent —— 含孔板应力分析助手")
    print("  用自然语言驱动有限元仿真")
    print("=" * 60)
    print()
    print("📖 你可以问我:")
    print("  • 分析这块板的最大应力")
    print("  • 把孔挪到 (40, 30) mm 看看")
    print("  • 孔半径改成 8 mm 应力多大?")
    print("  • 拉力加倍后会怎样?")
    print()
    print("💡 输入 'exit' / 'quit' / '退出' 结束对话")
    print("=" * 60)
    print()


def main():
    print_banner()
    
    # 启动 agent(只启动一次,后续所有问题共享同一个 MAPDL 实例)
    agent = SimulationAgent()
    
    # 退出命令的判断集合
    exit_words = {"exit", "quit", "退出", "再见", "bye", "q"}
    
    try:
        while True:
            # 读取用户输入
            try:
                query = input("\n👤 你: ").strip()
            except (EOFError, KeyboardInterrupt):
                # 用户按 Ctrl+C 或 Ctrl+D 也算退出
                print("\n\n收到退出信号...")
                break
            
            # 空输入跳过
            if not query:
                continue
            
            # 检查是否退出
            if query.lower() in exit_words:
                print("\n再见!👋")
                break
            
            # 调用 agent 处理
            try:
                answer = agent.run(query, verbose=True)
                print(f"\n🤖 Agent: {answer}")
            except Exception as e:
                print(f"\n❌ 处理出错: {e}")
                print("   你可以再试一次,或者换个问法。")
    
    finally:
        # 不管发生什么,最后都要清理 ANSYS 实例
        print("\n正在关闭 ANSYS...")
        agent.close()
        print("再见!")


if __name__ == "__main__":
    main()