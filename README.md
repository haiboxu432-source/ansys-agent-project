# ANSYS-Agent FEA-LLM

> 用自然语言 + 工程示意图驱动有限元仿真的智能助手。  
> 三阶段闭环：工程特征识别 → 几何感知网格自适应 → 视觉驱动自动建模。

## ✨ 功能演示

### 一句话跑仿真

### 上传图纸自动识别参数

### 工程顾问级输出（含理论对比 + 改进建议）

---

## 🏗️ 系统架构

```
┌─────────────────────────────────────────┐
│  用户输入 (自然语言 / 工程示意图)         │
└─────────────┬───────────────────────────┘
              ↓
   ┌──────────────────────────┐
   │ Stage C: 视觉识别         │  Qwen-VL-Max
   │   (从图纸提取参数)         │
   └──────────────────────────┘
              ↓
   ┌──────────────────────────┐
   │ Stage A: 特征识别 + 决策   │  DeepSeek-V4
   │   (识别 F01~F10 工程特征)  │
   └──────────────────────────┘
              ↓
   ┌──────────────────────────┐
   │ Stage B: 几何感知网格自适应 │
   │   (孔加密 / 拐角加密)      │
   └──────────────────────────┘
              ↓
   ┌──────────────────────────┐
   │ ANSYS MAPDL 求解          │
   └──────────────────────────┘
              ↓
   ┌──────────────────────────┐
   │ Stage A: 工程顾问解读      │
   │   (数值结果 → 理论对比 →   │
   │    特征解读 → 改进建议)    │
   └──────────────────────────┘
```

---

## 🎯 支持的问题类型

| # | 类型 | 接触机制 | 单元类型 |
|---|---|---|---|
| 1 | 含孔板 (plate_with_hole) | — | PLANE183 |
| 2 | L 支架 (l_bracket) | — | SOLID187 |
| 3 | 堆叠双板 (stacked_plates) | bonded | SOLID185 |
| 4 | T 形板 (t_plates) | frictional | SOLID185 |
| 5 | L 支架+底板 (l_bracket_on_base) | frictional + bonded | SOLID185 |
| 6 | 螺栓装配 (bolted_plates) | frictional + 4×bonded | SOLID185 |
| 7 | 热应力板 (plate_thermal) | (热-结构耦合) | SOLID226 |

---

## 🚀 快速开始

### 前提
- Windows 10/11
- ANSYS 2022 R1 (Mechanical APDL)
- Python 3.10+ (推荐用 Miniconda 创建独立环境)
- DeepSeek API Key（[申请](https://platform.deepseek.com)）
- 阿里云百炼 API Key（[申请](https://bailian.console.aliyun.com)）

### 安装

```bash
# 1. 克隆项目
git clone https://github.com/<your-username>/ansys-agent-project.git
cd ansys-agent-project

# 2. 创建 conda 环境
conda create -n ansys-agent python=3.10
conda activate ansys-agent

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置环境变量
cp .env.example .env
# 然后用你的编辑器打开 .env, 填入真实的 API key

# 5. 启动 UI
streamlit run ui/app.py
```

浏览器自动打开 http://localhost:8501，开始使用。

---

## 📂 项目结构

```
ansys-agent-project/
├── agent/                  # 核心 Agent 逻辑
│   ├── agent_loop.py       # 主循环 + 工具调用
│   ├── core.py             # AgentSession
│   ├── features.py         # Stage A: 10 个工程特征知识库
│   ├── llm_client.py       # DeepSeek 客户端封装
│   ├── prompts.py          # System prompt + 三段式输出规范
│   └── vision_recognizer.py # Stage C: Qwen-VL 视觉识别
├── apdl_templates/         # 参数化 APDL 模板 (7 个 problem_types)
├── problems/               # Problem 注册表 + 特征绑定
├── tools/                  # APDL 生成器 + 可视化工具
├── knowledge/              # 案例库
├── ui/                     # Streamlit Web UI
│   └── app.py
├── test_images/            # Stage C 测试图纸
├── .env.example            # 环境变量模板
├── requirements.txt
└── README.md
```

---

## 🔬 研究亮点

### Stage A: 工程顾问级 LLM 输出

LLM 不再"报数字"，而是按 **数值结果 → 系统自动操作 → 特征解读 → 工程判断** 四段式输出。  
内置 10 个工程特征知识库（F01 圆孔 / F02 拐角 / F05 螺栓预紧 / F06 热梯度 / ...），  
每次输出会主动引用理论公式（Howland、Kirsch、3D 约束放大 1/(1-2ν)）做对比。

### Stage B: 几何感知的网格自适应

| 问题 | 加密策略 | 关键数据 |
|---|---|---|
| F01 孔 | LSEL by 孔周边线 + KSCON 同心圆 | 用 30% 节点取得比全局精细更准的 Kt |
| F02 拐角 | KSEL 定位拐角关键点 + LSLK 选连接线 | 用同节点取得 31% 更高应力（揭示奇异性）|

### Stage C: 视觉驱动自动建模

基于 Qwen-VL-Max，从工程示意图识别几何 + 参数 + 载荷。  
**跨量纲零错误识别**：长度（mm → m）、应力（MPa → Pa，含拉力符号）、力（kN → N）、温度（°C 不变）。

---

## 🧪 验证数据（含理论对比）

### 含孔板 (F01)
| 实验 | 网格 | 加密 | 应力 (MPa) | 节点 | Kt 实测 | Kt 理论 (Howland) | 偏差 |
|---|---|---|---|---|---|---|---|
| 粗均匀 | 8mm | ❌ | 43.06 | 367 | 4.31 | 2.73 | 58% |
| 粗+加密 | 8mm | ✅ | 31.34 | 698 | **3.13** | 2.73 | **15%** |
| 全局精细 | 3mm | ❌ | 34.12 | 2347 | 3.41 | 2.73 | 25% |

### L 支架+底板 (F02 应力奇异)
| 实验 | 网格 | 加密 | 应力 (MPa) | 节点 |
|---|---|---|---|---|
| 粗均匀 | 8mm | ❌ | 272.46 | 805 |
| 粗+加密 | 8mm | ✅ | **474.69** | 2192 |
| 全局精细 | 5mm | ❌ | 360.93 | 2293 |

→ 加密让应力显著上升，**揭示拐角奇异性**

### 热应力板 (F06 多物理场)
| 项目 | 数值 |
|---|---|
| 温差 ΔT | 180 °C |
| 1D 约束理论 σ₁D | 453.6 MPa |
| 3D 全约束理论 σ₃D | 1,134 MPa |
| **仿真值** | **1,196.77 MPa** |
| **偏差** | **5.5%** |




## 📝 License

MIT License

---

## 🙏 致谢

- DeepSeek-V4 提供 LLM 推理能力
- 阿里通义 Qwen-VL-Max 提供视觉识别能力
- ANSYS Inc. 的 PyMAPDL 项目让 Python 操作 APDL 成为可能