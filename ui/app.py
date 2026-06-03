"""
ANSYS Agent Web 界面 (Streamlit 版本)

启动:
    streamlit run ui/app.py

浏览器自动打开 http://localhost:8501
"""
import sys
from pathlib import Path

# 项目根加入路径
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import streamlit as st
from agent.core import AgentSession


# ============================================================
# 页面配置
# ============================================================
st.set_page_config(
    page_title="ANSYS Agent",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ============================================================
# 单例 AgentSession (跨 Streamlit rerun 保活)
# ============================================================
@st.cache_resource(show_spinner="初始化 Agent (启动 ANSYS + 加载 LLM)...")
def get_session() -> AgentSession:
    print("=" * 60)
    print("初始化 AgentSession...")
    print("=" * 60)
    return AgentSession()


session = get_session()


# ============================================================
# 状态初始化
# ============================================================
if "messages" not in st.session_state:
    st.session_state.messages = []
if "outputs" not in st.session_state:
    st.session_state.outputs = {}
if "pending_input" not in st.session_state:
    st.session_state.pending_input = None
if "vision_result" not in st.session_state:
    st.session_state.vision_result = None

# ============================================================
# 工具函数
# ============================================================
def resolve_path(p):
    """相对路径转绝对路径"""
    if not p:
        return None
    pp = Path(p)
    if not pp.is_absolute():
        pp = ROOT / pp
    return str(pp) if pp.exists() else None


# ============================================================
# 顶部标题
# ============================================================
st.title("🤖 ANSYS Mechanical Agent")
st.caption("用自然语言驱动有限元仿真。输入需求,Agent 会自动建模、计算、出图。")
# ⭐ Day 2: 显示当前问题类型 + 可用类型
try:
    from problems.registry import list_templates
    from agent.agent_loop import CURRENT_PROBLEM

    all_types = list_templates()
    current = CURRENT_PROBLEM["type"]
    current_display = next(
        (t["display_name"] for t in all_types if t["name"] == current),
        current,
    )

    cols = st.columns([1, 3])
    with st.expander("🔧 高级选项 ", expanded=False):
        from agent.agent_loop import GLOBAL_OVERRIDE
        disable_refine = st.checkbox(
            "禁用自动加密",
            value=GLOBAL_OVERRIDE.get("no_refine", False),
            help="勾选后, 下一次仿真将关闭 F01 孔加密 和 F02 拐角加密. "
                "用于演示对照实验: 同一问题在『有/无自动加密』下的结果差异.",
        )
        GLOBAL_OVERRIDE["no_refine"] = disable_refine
        if disable_refine:
            st.warning("⚠️ 当前已禁用自动加密 — 仿真将使用全局均匀网格")
    with cols[0]:
        st.metric("当前问题类型", current_display)
    with cols[1]:
        type_list = " · ".join(f"`{t['display_name']}`" for t in all_types)
        st.caption(f"系统支持的问题类型:{type_list}")
except Exception as e:
    st.caption(f"(问题类型信息加载失败: {e})")
st.divider()


# ============================================================
# 左右两栏布局
# ============================================================
col_chat, col_output = st.columns([2, 3], gap="medium")

# ===== 左侧: 聊天区 =====
with col_chat:
    # ⭐ Stage C: 视觉识别面板
    with st.expander("📷 从图纸识别 (Stage C)", expanded=False):
        uploaded_file = st.file_uploader(
            "上传工程示意图 (PNG / JPG)",
            type=["png", "jpg", "jpeg"],
            help="支持简笔工程图、教科书示意图。系统会自动识别几何类型、尺寸、载荷。",
        )
        
        if uploaded_file is not None:
            # 显示预览
            st.image(uploaded_file, caption="待识别图片", use_container_width=True)
            
            # 识别按钮
            if st.button("🔍 开始识别", use_container_width=True, type="primary"):
                # 保存上传图片到临时路径
                import tempfile
                tmp_dir = ROOT / "outputs" / "uploaded_images"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                tmp_path = tmp_dir / uploaded_file.name
                with open(tmp_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                
                # 调视觉识别
                with st.spinner("⏳ Qwen-VL 识别中..."):
                    try:
                        from agent.vision_recognizer import VisionRecognizer
                        recognizer = VisionRecognizer()
                        result = recognizer.recognize(str(tmp_path))
                        st.session_state.vision_result = result
                    except Exception as e:
                        st.error(f"识别失败: {e}")
                        st.session_state.vision_result = None
        
        # 显示识别结果 + 让用户编辑确认
        vr = st.session_state.vision_result
        if vr:
            st.divider()
            st.markdown("**🎯 识别结果**")
            
            # 置信度提示
            conf = vr.get("confidence", 0)
            if conf >= 0.9:
                st.success(f"置信度: {conf:.0%} - 识别可靠")
            elif conf >= 0.7:
                st.warning(f"置信度: {conf:.0%} - 请核对参数")
            else:
                st.error(f"置信度: {conf:.0%} - 建议人工检查")
            
            # 备注
            if vr.get("raw_notes"):
                st.caption(f"备注: {vr['raw_notes']}")
            
            # 问题类型 (下拉框)
            try:
                from problems.registry import list_templates
                type_options = [t["name"] for t in list_templates()]
            except Exception:
                type_options = ["plate_with_hole", "l_bracket"]
            
            current_type = vr.get("problem_type", "unknown")
            if current_type not in type_options:
                current_type = type_options[0]
            
            picked_type = st.selectbox(
                "问题类型",
                type_options,
                index=type_options.index(current_type),
                key="vision_picked_type",
            )
            
            # 参数表单 (可编辑)
            st.markdown("**参数 (可编辑)**")
            edited_params = {}
            for k, v in vr.get("params", {}).items():
                # 数值用 number_input
                if isinstance(v, (int, float)):
                    # load_pres 等大数用科学计数法显示
                    if abs(v) >= 1000:
                        edited_params[k] = st.number_input(
                            k, value=float(v), format="%.4e",
                            key=f"vision_param_{k}",
                        )
                    else:
                        edited_params[k] = st.number_input(
                            k, value=float(v), format="%.6f",
                            key=f"vision_param_{k}",
                        )
                else:
                    edited_params[k] = st.text_input(
                        k, value=str(v), key=f"vision_param_{k}",
                    )
            
            # ⭐ 方向四: 边界条件位置 (视觉识别)
            st.markdown("**🛡️ 边界条件位置 (视觉识别)**")
            from agent.vision_recognizer import VisionRecognizer
            _bc_params = VisionRecognizer.bc_hints_to_params(vr)   # 安全映射 (低置信自动回退)
            _hints = vr.get("bc_hints", {}) or {}
            _bc_conf = vr.get("bc_confidence", 0.0)

            # 面 token -> 中文方位 (展示友好)
            _face_cn = {
                "x_min": "左端", "x_max": "右端",
                "y_min": "下边", "y_max": "上边",
                "z_min": "底面", "z_max": "顶面",
            }
            def _face_label(f):
                if not f:
                    return "(未识别)"
                base = f.split("@")[0]
                vol = ("，" + f.split("@")[1]) if "@" in f else ""
                return f"{_face_cn.get(base, base)} ({f}){vol if vol else ''}"

            if _bc_params:
                # 识别到且置信度达标 -> 显示并将随仿真生效
                c1, c2 = st.columns(2)
                with c1:
                    st.info(f"固定端: {_face_label(_bc_params.get('fix_face'))}")
                with c2:
                    st.info(f"受载端: {_face_label(_bc_params.get('load_face'))}")
                if _hints.get("fix_symbol") or _hints.get("load_symbol"):
                    st.caption(
                        f"识别依据: 约束={_hints.get('fix_symbol','-')}; "
                        f"载荷={_hints.get('load_symbol','-')}"
                    )
                st.success(f"BC 位置置信度: {_bc_conf:.0%} — 将按此位置施加约束/载荷")
            else:
                # 识别到符号但未透传 (装配体 或 置信度不足)
                _has_assembly_face = any(
                    "@" in str(_hints.get(k, "")) for k in ("fix_face", "load_face")
                )
                if _has_assembly_face:
                    # 装配体: VL 认出了符号, 但零件归属由模板写死保证 (避免 volu 猜错)
                    st.info(
                        f"固定端: {_face_label(_hints.get('fix_face'))} ｜ "
                        f"受载端: {_face_label(_hints.get('load_face'))}"
                    )
                    if _hints.get("fix_symbol") or _hints.get("load_symbol"):
                        st.caption(
                            f"识别依据: 约束={_hints.get('fix_symbol','-')}; "
                            f"载荷={_hints.get('load_symbol','-')}"
                        )
                    st.success(
                        f"BC 位置置信度: {_bc_conf:.0%} — 装配体的约束/载荷将按"
                        f"系统的零件归属规则自动施加 (零件编号由模板保证, 不依赖视觉猜测)"
                    )
                elif _hints:
                    st.warning(
                        f"⚠️ BC 位置置信度 {_bc_conf:.0%} 偏低 (<60%)，"
                        f"为安全起见将使用模板默认施加位置 (不采用视觉识别的位置)。"
                    )
                else:
                    st.caption("(未识别到约束/载荷符号，使用模板默认施加位置)")

            # 确认按钮 → 把参数转成自然语言, 推送到聊天框
            if st.button("✅ 确认参数并跑仿真", use_container_width=True, type="primary"):
                # ⭐ 方向四: 数值参数 + BC 位置参数 一起带上
                all_params = {**edited_params, **_bc_params}
                params_text = ", ".join(f"{k}={v}" for k, v in all_params.items())
                bc_note = ""
                if _bc_params:
                    bc_note = (
                        f" 其中 fix_face/load_face 是从图纸的约束/载荷符号识别出的"
                        f"施加位置，请原样传给 run_simulation。"
                    )
                instruction = (
                    f"我从工程图上识别到一个 {picked_type} 类型的问题, "
                    f"参数如下: {params_text}。{bc_note}"
                    f"请先调用 select_problem_type('{picked_type}'), "
                    f"然后用上述参数跑 run_simulation, 并按 Stage A/B 格式输出结果。"
                )
                st.session_state.pending_input = instruction
                st.session_state.vision_result = None   # 清除, 避免重复
                st.rerun()
                # ⭐ 真实 CAD 件 (STEP) 上传面板
    with st.expander("📐 上传 CAD 模型 (STEP)", expanded=False):
        cad_file = st.file_uploader(
            "上传 STEP 文件 (.step / .stp)",
            type=["step", "stp"],
            help="真实 CAD 零件。系统会自动网格、识别受载/固定孔、求解应力。",
            key="cad_uploader",
        )
        cad_load = st.number_input(
            "载荷大小 (N, 施加在受载孔区)", value=10000.0, step=1000.0,
            key="cad_load_n",
        )
        if cad_file is not None and st.button("🔧 分析 CAD 模型", use_container_width=True, type="primary"):
            tmp_dir = ROOT / "outputs" / "uploaded_cad"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp_path = tmp_dir / cad_file.name
            with open(tmp_path, "wb") as f:
                f.write(cad_file.getbuffer())
            instruction = (
                f"请分析这个真实 CAD 零件: {tmp_path}, "
                f"载荷 {cad_load} N。调用 run_cad_simulation 工具, "
                f"并按数值结果 + 特征识别摘要 + 边界条件自检 的格式输出。"
            )
            st.session_state.pending_input = str(instruction)
            st.rerun()
    st.subheader("💬 对话")

    # 消息历史 (固定高度滚动容器)
    chat_box = st.container(height=480, border=True)
    with chat_box:
        if not st.session_state.messages:
            st.markdown(
                "<div style='text-align:center;color:#888;padding:160px 0;'>"
                "👋 输入下方需求或点击右下角的示例开始"
                "</div>",
                unsafe_allow_html=True,
            )
        for msg in st.session_state.messages:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

    # 操作按钮
    btn_col1, btn_col2 = st.columns(2)
    with btn_col1:
        if st.button("🗑️ 清空对话", use_container_width=True):
            session.reset()
            st.session_state.messages = []
            st.session_state.outputs = {}
            st.rerun()

    with btn_col2:
        with st.popover("💡 示例问题", use_container_width=True):
            examples = [
                "帮我分析一下这块板的最大应力",
                "把孔挪到 (30, 30) mm 看看",
                "孔半径改成 8mm 再算一次",
                "拉力加倍到 10000N,应力多大?",
                "给我出一张应力云图",
                "再出一张位移云图",
            ]
            for ex in examples:
                if st.button(ex, key=f"ex_{hash(ex)}", use_container_width=True):
                    st.session_state.pending_input = ex
                    st.rerun()


# ===== 右侧: 输出区 (Tabs) =====
with col_output:
    # tabs = st.tabs(["📊 应力云图", "📐 位移云图", "🎮 3D 交互", "📈 迭代曲线"])
    tabs = st.tabs(["📊 应力云图", "📐 位移云图", "🎮 3D 交互", "📈 迭代曲线", "📁 案例库"])

    outputs = st.session_state.outputs

    with tabs[0]:
        stress = resolve_path(outputs.get("stress_png"))
        if stress:
            st.image(stress, caption="Von Mises 应力分布", use_container_width=True)
        else:
            st.info("📊 运行仿真后, 应力云图会显示在这里")

    with tabs[1]:
        disp = resolve_path(outputs.get("displacement_png"))
        if disp:
            st.image(disp, caption="位移分布", use_container_width=True)
        else:
            st.info("📐 运行仿真后, 位移云图会显示在这里")

    with tabs[2]:
        html_p = resolve_path(outputs.get("stress_3d_html"))
        if html_p:
            html_content = Path(html_p).read_text(encoding="utf-8")
            st.components.v1.html(html_content, height=520, scrolling=False)
        else:
            st.info("🎮 3D 交互模型 — 功能开发中 (Day 7 下午接入)")

    with tabs[3]:
        log = outputs.get("iteration_log")
        if log:
            import pandas as pd
            df = pd.DataFrame(log)
            metric_key = next(
                (k for k in ("max_stress", "max_von_mises_mpa") if k in df.columns),
                None,
            )
            if metric_key:
                st.line_chart(df, x="step", y=metric_key)
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("📈 智能优化时这里会出现收敛曲线 (Day 7 下午接入)")
            
    with tabs[4]:
            try:
                from knowledge.case_db import CaseDB
                db = CaseDB.instance()
                total = db.count()
                if total > 0:
                    st.markdown(f"**已沉淀 {total} 个历史案例** (按时间倒序)")
                    import pandas as pd
                    df = pd.DataFrame(db.list_cases(limit=50))
                    st.dataframe(df, use_container_width=True, hide_index=True, height=480)
                else:
                    st.info("📁 还没有案例。运行任何仿真都会自动入库,后续可以在这里查看。")
            except Exception as e:
                st.error(f"案例库加载失败: {e}")

# ============================================================
# 底部输入框 (Streamlit 自动固定在底部)
# ============================================================
user_input = st.chat_input("输入需求 (例如: 帮我分析这块板的最大应力)")

# 来自 Example 按钮的输入
if st.session_state.pending_input:
    user_input = st.session_state.pending_input
    st.session_state.pending_input = None

if user_input:
    # 1. 立刻把用户消息推入历史
    st.session_state.messages.append({"role": "user", "content": user_input})

    # 2. 调 Agent (阻塞, 等 ANSYS 跑完)
    with st.spinner("⏳ Agent 思考中, ANSYS 仿真运行中..."):
        try:
            reply, outputs = session.chat(user_input)
        except Exception as e:
            import traceback
            traceback.print_exc()
            reply = f"❌ 出错: `{type(e).__name__}: {e}`"
            outputs = {}

    # 3. 把 Agent 回复推入历史
    st.session_state.messages.append({"role": "assistant", "content": reply})
    st.session_state.outputs = outputs

    # 4. 重新渲染整个页面
    st.rerun()
