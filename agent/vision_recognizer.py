"""
视觉识别模块 (Stage C - Day 1)
用 Qwen-VL-Max 把工程示意图转成结构化参数 dict.

调用流程:
    recognizer = VisionRecognizer()
    result = recognizer.recognize(image_path="...")
    # result = {
    #     "problem_type": "plate_with_hole",
    #     "params": {"plate_w": 0.1, ...},
    #     "confidence": 0.99,
    #     "raw_notes": "...",
    #     "raw_response": "..."  # 原始 LLM 输出, 调试用
    # }
"""
import os
import json
import base64
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()


class VisionRecognizer:
    """工程示意图视觉识别 (基于 Qwen-VL-Max)."""
    
    def __init__(self, model: str = "qwen-vl-max"):
        api_key = os.getenv("DASHSCOPE_API_KEY")
        if not api_key:
            raise ValueError("找不到 DASHSCOPE_API_KEY, 请检查 .env 文件")
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        )
        self.model = model
    
    def recognize(self, image_path: str) -> dict:
        """
        识别一张工程示意图, 返回结构化结果.
        
        Parameters
        ----------
        image_path : str
            图片绝对路径
        
        Returns
        -------
        dict 含 problem_type, params, confidence, raw_notes, raw_response
        """
        # 1. 加载图片
        with open(image_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode("utf-8")
        
        # 2. 调用 Qwen-VL
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{image_b64}"},
                    },
                    {"type": "text", "text": self._build_prompt()},
                ],
            }
        ]
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.1,
        )
        raw = response.choices[0].message.content
        
        # 3. 解析 JSON
        return self._parse(raw)
    
    def _build_prompt(self) -> str:
        return """你看到的是一张工程力学示意图。请识别并以 JSON 格式回答:

1. **problem_type** (字符串): 零件类型, 必须从以下选 (注意精确匹配):
   "plate_with_hole" - 含孔矩形板, 受拉/压
   "l_bracket" - L 型支架, 受弯曲
   "stacked_plates" - 两块板焊接叠加
   "t_plates" - T 形板组合
   "l_bracket_on_base" - L 支架坐在底板上, 含螺栓夹紧+推力
   "bolted_plates" - 螺栓贯穿两块板, 预紧+剪切
   "plate_thermal" - 矩形板带温度场 (热应力)
   "unknown" - 都不像

2. **params** (对象): 图中标注的具体数值, 单位换算成 SI (米/帕):
   长度类 (mm 要 / 1000): plate_w, plate_h, plate_t, hole_r, hole_x, hole_y, arm_v_h, arm_v_w, arm_h_l, arm_h_w, depth, ...
   应力类 (MPa 要 * 1e6, 拉力为负): load_pres, shear_pres, clamp_pres
   力 (kN 要 * 1000): preload
   温度 (摄氏度, 不变): temp_hot, temp_cold
   只填**图上明确标注**的数, 没标的不要瞎猜.

3. **confidence** (浮点数, 0-1): 你对识别准确度的自评
   0.9-1.0 = 图清晰, 标注完整
   0.7-0.9 = 大部分清楚, 个别参数不确定
   < 0.7 = 不确定, 建议人工核对

4. **raw_notes** (字符串): 任何观察或不确定的地方

请严格按 JSON 输出, 不要写 markdown 代码块, 直接 {} 包围。"""
    
    def _parse(self, raw: str) -> dict:
        """解析 LLM 的 JSON 输出, 容错处理."""
        text = raw.strip()
        # 去掉可能的 markdown 标记
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.rstrip("`").strip()
        
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            return {
                "problem_type": "unknown",
                "params": {},
                "confidence": 0.0,
                "raw_notes": f"JSON 解析失败: {e}",
                "raw_response": raw,
            }
        
        return {
            "problem_type": data.get("problem_type", "unknown"),
            "params": data.get("params", {}),
            "confidence": float(data.get("confidence", 0.0)),
            "raw_notes": data.get("raw_notes", ""),
            "raw_response": raw,
        }


# ----------- 单元测试 -----------
if __name__ == "__main__":
    recognizer = VisionRecognizer()
    
    test_image = r"E:\ansys-agent-project\figure\Gemini_Generated_Image_7ssrer7ssrer7ssr.png"
    print(f"识别图片: {test_image}")
    
    result = recognizer.recognize(test_image)
    
    print("\n========== 识别结果 ==========")
    print(f"问题类型: {result['problem_type']}")
    print(f"置信度:   {result['confidence']:.2f}")
    print(f"参数:")
    for k, v in result['params'].items():
        print(f"  {k}: {v}")
    print(f"备注:    {result['raw_notes']}")