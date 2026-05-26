"""
Stage C 可行性验证: Qwen-VL-Max 视觉识别测试
"""
import os
import base64
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()  # 加载 .env 里的 DASHSCOPE_API_KEY

# ============= 1. 加载图片 (改成你电脑上图的实际路径) =============
IMAGE_PATH = r"E:\ansys-agent-project\figure\Gemini_Generated_Image_7ssrer7ssrer7ssr.png"

with open(IMAGE_PATH, "rb") as f:
    image_b64 = base64.b64encode(f.read()).decode("utf-8")

# ============= 2. 创建 Qwen-VL 客户端 =============
client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)

# ============= 3. 视觉识别 prompt =============
RECOGNITION_PROMPT = """你看到的是一张工程力学示意图。请仔细识别并以 JSON 格式回答:

1. **geometry_type** (字符串): 图描述的零件类型, 从以下选: 
   "plate_with_hole" / "l_bracket" / "stacked_plates" / "t_plates" / 
   "l_bracket_on_base" / "bolted_plates" / "plate_thermal" / "unknown"

2. **load_direction** (字符串): 力的方向, "X" (水平) 或 "Y" (垂直)

3. **dimensions** (对象): 图中标注的具体数值, 单位换算成米 (mm 要 / 1000)
   - plate_w: 板宽 (米)
   - plate_h: 板高 (米)
   - plate_t: 板厚 (米)
   - hole_r: 孔半径 (米)
   - load_pres: 载荷 (帕, 拉力为负数, MPa 要 * 1e6)
   - (其他相关参数)

4. **confidence** (浮点数, 0-1): 你对识别准确度的自评

5. **notes** (字符串): 任何额外观察或不确定的地方

请严格按 JSON 格式输出, 不要写代码块标记, 直接输出 {} 包围的内容。"""

# ============= 4. 构造带图像的消息 =============
messages = [
    {
        "role": "user",
        "content": [
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{image_b64}"},
            },
            {"type": "text", "text": RECOGNITION_PROMPT},
        ],
    }
]

# ============= 5. 调用 Qwen-VL-Max =============
print("调用 Qwen-VL-Max 视觉识别中...")
response = client.chat.completions.create(
    model="qwen-vl-max",
    messages=messages,
    temperature=0.1,
)

# ============= 6. 打印结果 =============
print("\n" + "=" * 60)
print("Qwen-VL-Max 视觉识别结果:")
print("=" * 60)
print(response.choices[0].message.content)
print("=" * 60)

# ============= 7. 尝试解析 JSON =============
print("\n尝试解析为 JSON:")
import json
try:
    result_text = response.choices[0].message.content.strip()
    # 去掉可能的 ```json``` 标记
    if result_text.startswith("```"):
        result_text = result_text.split("```")[1]
        if result_text.startswith("json"):
            result_text = result_text[4:]
    parsed = json.loads(result_text)
    print(json.dumps(parsed, indent=2, ensure_ascii=False))
except json.JSONDecodeError as e:
    print(f"⚠️ JSON 解析失败: {e}")
    print("(但原始输出可能仍然可用)")