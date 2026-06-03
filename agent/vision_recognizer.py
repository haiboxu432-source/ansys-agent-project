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
   应力类 (MPa 要 * 1e6): load_pres, shear_pres, clamp_pres
   力 (kN 要 * 1000): preload
   温度 (摄氏度, 不变): temp_hot, temp_cold
   ⚠️ 参数名严格约定 (不要自创名字):
   - 含孔板/L支架的拉压载荷, 以及 L支架+底板装配的"水平推力", 一律用 load_pres
     (拉力为负; L支架+底板的推力为正)。**不要用 push_pres 这种名字!**
   - L支架+底板/螺栓装配的"预压/夹紧力" 用 clamp_pres (正数)。
   - 螺栓装配的"剪切推力" 用 shear_pres; 螺栓"预紧力"(单位N) 用 preload。
   只填**图上明确标注**的数, 没标的不要瞎猜.

3. **bc_hints** (对象): ⭐ 识别图中的"约束符号"和"载荷符号"的几何位置。
   工程图惯例:
   - 约束(固定)符号: 三角形支座 ▲、斜线阴影(剖面线)、墙体填充、固定铰支座
   - 载荷符号: 箭头 →←↑↓ (单箭头=力/压力)、分布箭头(均布载荷)、温度标注
   请判断这些符号贴在零件的**哪条边/哪个面**, 用方位词回答:
   - 2D 零件用: "x_min"(左边) / "x_max"(右边) / "y_min"(下边) / "y_max"(上边)
   - 3D/装配体再追加零件序号, 如 "z_min@V1"(1号件底面)
   字段:
     "fix_face":  约束符号所在的面 (字符串, 如 "x_min"); 没识别到填 null
     "load_face": 载荷符号所在的面 (字符串, 如 "x_max"); 没识别到填 null
     "load_dir":  载荷箭头方向 (字符串: "+x"/"-x"/"+y"/"-y"/"+z"/"-z"); 不确定填 null
     "fix_symbol":  你据以判断约束的符号描述 (字符串, 如 "左边三角形支座")
     "load_symbol": 你据以判断载荷的符号描述 (字符串, 如 "右边水平向右的箭头")
   注意: 这一项是"位置"识别, 与 params 里的"数值"识别相互独立。
   即使没有数值标注, 只要看到符号也要填 fix_face/load_face。

4. **confidence** (浮点数, 0-1): 你对识别准确度的自评
   0.9-1.0 = 图清晰, 标注完整
   0.7-0.9 = 大部分清楚, 个别参数不确定
   < 0.7 = 不确定, 建议人工核对

5. **bc_confidence** (浮点数, 0-1): ⭐ 你对 bc_hints(符号位置)识别的单独自评。
   符号常比数值更难辨认, 故单独打分。低于 0.6 时系统会忽略 bc_hints,
   回退到模板默认施加位置。

6. **raw_notes** (字符串): 任何观察或不确定的地方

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
            "bc_hints": data.get("bc_hints", {}) or {},          # ⭐ 方向四
            "bc_confidence": float(data.get("bc_confidence", 0.0)),  # ⭐ 方向四
            "raw_notes": data.get("raw_notes", ""),
            "raw_response": raw,
        }

    # ========================================================
    # ⭐ 方向四: 把视觉识别的 BC 符号位置映射成方向一的参数
    # ========================================================
    @staticmethod
    def bc_hints_to_params(result: dict, min_bc_confidence: float = 0.6) -> dict:
        """
        把 recognize() 结果里的 bc_hints 转成可直接合并进 run_simulation
        的参数 (fix_face / load_face), 供方向一的 get_bc_zones 使用。

        安全策略:
          - bc_confidence 低于阈值 -> 返回空 dict (回退到模板默认施加位置),
            因为施加位置错误比识别不出更危险。
          - 只透传合法的 face token, 非法值丢弃。
          - ★ 装配体 (face 带 @Vn 零件编号) 一律不透传零件归属:
            VL 不知道系统内部 V1/V2/V3 的约定, 猜的 volu 极易出错
            (实测把竖直臂 V3 的推力面认成 V2)。装配体的 volu/face
            由 problem 类的 get_bc_zones_split 写死保证正确, VL 只
            负责识别"问题类型 + 数值参数", 不负责 BC 的零件归属。

        Parameters
        ----------
        result : dict
            recognize() 的返回值。
        min_bc_confidence : float
            低于此值则忽略视觉 BC 提示 (默认 0.6)。

        Returns
        -------
        dict
            单零件: {"fix_face": "x_min", "load_face": "x_max"} 或子集;
            装配体或低置信: {} (一律回退到模板写死的 BC 位置)。

        Examples
        --------
        >>> r = recognizer.recognize("drawing.png")
        >>> bc_params = VisionRecognizer.bc_hints_to_params(r)
        >>> params = {**r["params"], **bc_params}   # 数值 + 位置 一起喂给仿真
        """
        BASE_FACES = {"x_min", "x_max", "y_min", "y_max", "z_min", "z_max"}

        if result.get("bc_confidence", 0.0) < min_bc_confidence:
            return {}

        hints = result.get("bc_hints", {})

        def _single_part_face(f):
            """只接受单零件的纯 face token; 带 @Vn 的装配体 face 一律拒绝。"""
            if not isinstance(f, str):
                return None
            if "@" in f:
                return None   # ★ 装配体: 不透传 VL 猜的零件归属
            return f if f in BASE_FACES else None

        out = {}
        fix = _single_part_face(hints.get("fix_face"))
        load = _single_part_face(hints.get("load_face"))
        if fix:
            out["fix_face"] = fix
        if load:
            out["load_face"] = load
        return out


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