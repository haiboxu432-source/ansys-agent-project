"""
LLM 客户端封装

负责:
- 加载 API key
- 调用 DeepSeek(兼容 OpenAI SDK)
- 支持 function calling
"""
import os
import json
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()


class LLMClient:
    """LLM 客户端(默认用 DeepSeek)"""
    
    def __init__(
        self,
        model: str = "deepseek-chat",
        api_key: str = None,
        base_url: str = "https://api.deepseek.com",
    ):
        api_key = api_key or os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise ValueError("找不到 API key,请检查 .env 文件")
        
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model
    
    def chat(
        self,
        messages: list,
        tools: list = None,
        temperature: float = 0.3,
    ):
        """
        发送消息给 LLM,支持工具调用
        
        Parameters
        ----------
        messages : list[dict]
            对话历史,例如 [{"role": "user", "content": "你好"}]
        tools : list[dict] | None
            工具描述列表(OpenAI function calling 格式)
        temperature : float
            采样温度,0 最确定,1 最发散。工具调用场景用 0.3
        
        Returns
        -------
        Message 对象,含 .content(文字回复)和 .tool_calls(工具调用列表)
        """
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        
        response = self.client.chat.completions.create(**kwargs)
        return response.choices[0].message


# ----------- 单元测试 -----------
if __name__ == "__main__":
    print("测试 1: 普通对话")
    print("-" * 50)
    client = LLMClient()
    msg = client.chat([
        {"role": "user", "content": "用一句话说,什么是 von Mises 应力?"}
    ])
    print(msg.content)
    print()
    
    print("测试 2: Function Calling")
    print("-" * 50)
    
    fake_tools = [{
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询某城市的天气",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名"}
                },
                "required": ["city"]
            }
        }
    }]
    
    msg = client.chat(
        messages=[{"role": "user", "content": "北京今天天气怎么样?"}],
        tools=fake_tools,
    )
    
    if msg.tool_calls:
        print("LLM 想调用工具:")
        for tc in msg.tool_calls:
            print(f"  函数: {tc.function.name}")
            print(f"  参数: {tc.function.arguments}")
    else:
        print("LLM 直接回答:", msg.content)