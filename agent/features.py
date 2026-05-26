"""
工程特征知识库 (阶段 A - 几何感知 / 特征识别)

每个特征卡都是一个 dict, 提供给 LLM 用来:
  1. 识别本次仿真涉及的工程特征
  2. 套用解析理论做对比验证
  3. 给出工程级解读和改进建议

10 个特征覆盖了系统当前所有 7 个问题类型可能出现的物理现象。

使用方式 (在 prompts.py 中):
    from agent.features import format_for_prompt
    SYSTEM_PROMPT += format_for_prompt()

使用方式 (在 problems/*.py 中):
    def detect_features(self, params, result):
        return ["F01_hole_stress_concentration", "F08_thin_plate"]
"""

# ============================================================
# 特征卡片库
# ============================================================

FEATURES = {

    # --------- F01: 圆孔应力集中 (含孔板) ---------
    "F01_hole_stress_concentration": {
        "id": "F01",
        "name": "圆孔应力集中",
        "category": "stress_concentration",
        "description": "矩形板上圆孔在均匀拉伸下产生应力集中, 最大应力在孔的左右两侧 (与载荷方向垂直)。",
        "triggers": {
            "problem_types": ["plate_with_hole"],
            "required_params": ["hole_r"],
        },
        "theory": {
            "formula_infinite_plate": "Kt = 3.0 (Kirsch 解, 无限大板)",
            "formula_finite_width": "Kt_finite = 3.0 - 3.13*(2r/W) + 3.66*(2r/W)^2 - 1.53*(2r/W)^3  (Howland)",
            "max_stress_location": "孔的左右两侧 (y = hole_y, x = hole_x ± hole_r)",
            "reference": "Pilkey, Peterson's Stress Concentration Factors, 3rd ed.",
        },
        "engineering_check": {
            "compute_kt_actual": "Kt = max_von_mises / nominal_stress, 其中 nominal_stress = |load_pres|",
            "tolerance": "实测 Kt 与理论 Kt 偏差 < 20% 视为网格充分",
            "warning_if_d_over_W_gt": 0.5,
            "fail_modes": ["孔边疲劳裂纹萌生 (低周疲劳)", "孔边局部塑性屈服"],
            "design_recommendations": [
                "孔径接近板宽 (2r/W > 0.5) 时 Kt 急剧增大, 建议增大板宽或减小孔径",
                "孔边冷挤压可使疲劳寿命提升 3-10 倍",
                "用椭圆孔 (长轴沿载荷方向) 替代圆孔可大幅降低 Kt",
            ],
        },
        "interpretation_template": (
            "本次涉及 **圆孔应力集中** 特征:\n"
            "- 实测 Kt = max_stress / nominal_stress = {kt_actual:.2f}\n"
            "- 理论 Kt (有限宽修正) = {kt_theoretical:.2f}\n"
            "- 偏差 {kt_deviation:.1%}, {judgement_text}\n"
            "- 应力集中点位置: 孔的左右两侧 (与载荷方向垂直)"
        ),
    },

    # --------- F02: 几何拐角应力集中 (L 形/T 形/锐角) ---------
    "F02_geometric_corner": {
        "id": "F02",
        "name": "几何拐角应力集中",
        "category": "stress_concentration",
        "description": (
            "L 形或 T 形结构在拐角内侧 (凹角) 产生应力集中。"
            "若不加圆角, 数学上是应力奇异点 (Kt → ∞), "
            "实际数值结果强烈依赖网格精度。"
        ),
        "triggers": {
            "problem_types": ["l_bracket", "l_bracket_on_base"],
            "geometric_features": "尖锐内角 (无圆角)",
        },
        "theory": {
            "sharp_corner": "理论上 Kt → ∞, 数值结果受网格控制",
            "fillet_correction": "加 R 圆角后 Kt 经验公式: Kt ≈ 1 + 2*sqrt(t/R), t=臂厚, R=圆角",
            "rule_of_thumb": "R = t/4 时 Kt 通常降到 2-3 量级",
            "reference": "Roark's Formulas for Stress and Strain, Table 17.1",
        },
        "engineering_check": {
            "check_mesh_in_corner": "网格在拐角处应 < 臂厚的 1/5",
            "must_disclaim": "本结果数值受网格影响, 取拐角附近若干节点平均值更可信",
            "design_recommendations": [
                "加 R5 圆角通常可降 Kt 约 30-40%",
                "加肋板可在不动几何的前提下分散应力",
                "改用更厚的臂截面降低名义弯曲应力",
            ],
        },
        "interpretation_template": (
            "本次涉及 **几何拐角应力集中** 特征:\n"
            "- 应力最大点位于拐角内侧 (凹角处)\n"
            "- 由于未建模圆角, 此处理论上为应力奇异点, 数值依赖网格\n"
            "- 实际工程中应在拐角加 R 圆角, 经验值 R ≈ t/4 可使 Kt 降至 2-3"
        ),
    },

    # --------- F03: 焊接接头 (bonded 接触模拟) ---------
    "F03_weld_joint": {
        "id": "F03",
        "name": "焊接接头 (bonded 接触)",
        "category": "joining",
        "description": (
            "用 bonded 接触模拟焊接, 两零件节点自由度永久绑定。"
            "这种简化不包含焊缝几何细节、不包含焊接残余应力、"
            "不包含热影响区材料弱化, 故只能给出名义应力, "
            "实际焊接结构寿命会偏低。"
        ),
        "triggers": {
            "problem_types": ["stacked_plates"],
            "contact_types": ["bonded"],
        },
        "theory": {
            "bonded_behavior": "节点位移完全连续, 等效于零件融合",
            "residual_stress_estimate": "实际焊接残余应力可达 0.5-0.8 倍屈服强度",
            "fatigue_strength_reduction": "焊接接头疲劳寿命比母材低 30-60%",
            "reference": "IIW 焊接结构设计规范 / AWS D1.1",
        },
        "engineering_check": {
            "must_disclaim": "本仿真不包含焊接残余应力, 实际寿命可能偏低 30-50%",
            "design_recommendations": [
                "焊后退火可消除 50-80% 残余应力",
                "焊趾 (weld toe) 处通常是疲劳裂纹起源, 实际工程要做焊缝细化",
                "若需更精确, 应在焊缝处加 element birth/death 模拟焊接热历程",
            ],
        },
        "interpretation_template": (
            "本次涉及 **焊接接头** 特征 (bonded 接触模拟):\n"
            "- bonded 接触面应力分布连续, 这是简化模型的特点\n"
            "- 不包含焊接残余应力, 实际寿命比仿真值偏低 30-50%\n"
            "- 焊趾处是疲劳裂纹起源, 仿真无法捕捉, 需细化建模"
        ),
    },

    # --------- F04: 摩擦接触界面 ---------
    "F04_frictional_interface": {
        "id": "F04",
        "name": "摩擦接触界面",
        "category": "contact",
        "description": (
            "frictional 接触允许分离和滑移, 切向力受 μ × N 限制。"
            "工程关注点是: 接触是否分离? 是否滑移? 安全系数多少?"
        ),
        "triggers": {
            "problem_types": ["t_plates", "l_bracket_on_base", "bolted_plates"],
            "contact_types": ["frictional"],
        },
        "theory": {
            "coulomb_law": "切向力 τ ≤ μ × N (法向压力)",
            "no_slip_condition": "施加切向力 < μ × N 时, 不滑移; 反之滑移",
            "typical_mu_values": {
                "steel-steel (干)": 0.15,
                "steel-steel (典型)": 0.2,
                "steel-steel (粗糙)": 0.3,
                "steel-steel (润滑)": 0.05,
            },
            "reference": "Coulomb friction model, ANSYS Contact Technology Guide",
        },
        "engineering_check": {
            "compute_safety_factor": (
                "SF = (μ × normal_force) / shear_force\n"
                "其中 normal_force ≈ preload 或 clamp_pres × contact_area\n"
                "shear_force ≈ shear_pres × shear_face_area"
            ),
            "judgement_rules": {
                "SF > 1.5": "充分安全, 不滑移",
                "1.2 < SF < 1.5": "临界, 会有微滑 (< 100 μm)",
                "1.0 < SF < 1.2": "刚好够, 滑移量级可达数百 μm",
                "SF < 1.0": "失效, 接触面大幅滑移",
            },
            "slip_indicator": "上板底面 X 位移 < 30 μm 视为无显著滑移",
        },
        "interpretation_template": (
            "本次涉及 **摩擦接触界面** 特征:\n"
            "- 法向夹紧力 ≈ {normal_force:.1f} kN\n"
            "- 切向推力 ≈ {shear_force:.1f} kN\n"
            "- 摩擦力上限 = μ × N = {friction_max:.1f} kN\n"
            "- 安全系数 SF = {safety_factor:.2f} → {judgement_text}"
        ),
    },

    # --------- F05: 螺栓预紧 ---------
    "F05_bolted_preload": {
        "id": "F05",
        "name": "螺栓预紧载荷",
        "category": "preload",
        "description": (
            "螺栓预紧的核心物理是建立板间夹紧力, 进而通过摩擦力抵抗剪切。"
            "本系统使用等效压力法 (在螺栓头顶面加压力) 替代 PRETS179, "
            "板间夹紧物理保留, 但螺栓内部应力数值是上界估计。"
        ),
        "triggers": {
            "problem_types": ["bolted_plates"],
            "required_params": ["preload"],
        },
        "theory": {
            "equivalent_pressure": "P_eq = preload / (π × bolt_r_head²)",
            "shaft_stress_real": "σ_shaft = preload / (π × bolt_r_shaft²)",
            "typical_preload_M8_grade88": "15-20 kN",
            "typical_preload_M16_grade88": "50-80 kN",
            "key_physics": "preload → 板间法向力 → μ × N = 摩擦力上限",
            "reference": "VDI 2230 螺栓连接设计指南",
        },
        "engineering_check": {
            "must_disclaim": (
                "螺栓内部最大应力 (云图中红色区域) 是等效压力法的数值 artifact, "
                "不是真实螺栓应力。关注重点是板间夹紧力和摩擦防滑。"
            ),
            "design_recommendations": [
                "推荐预紧力为螺栓屈服强度的 60-70%",
                "拧紧扭矩 T ≈ 0.2 × preload × d (d 为公称直径)",
                "8.8 级 M8: T ≈ 24 N·m → preload 约 15 kN",
                "8.8 级 M16: T ≈ 195 N·m → preload 约 60 kN",
            ],
        },
        "interpretation_template": (
            "本次涉及 **螺栓预紧** 特征 (等效压力法模拟):\n"
            "- 预紧力 {preload_kN:.1f} kN → 等效压力 {equiv_pres_MPa:.0f} MPa\n"
            "- ⚠️ 螺栓内部应力 {bolt_stress_MPa:.0f} MPa 是数值 artifact, 不可作屈服判断\n"
            "- 关注重点: 板间法向力 ≈ {preload_kN:.1f} kN, "
            "可提供摩擦力 μ × N = {friction_max:.1f} kN"
        ),
    },

    # --------- F06: 热梯度 (热-结构耦合) ---------
    "F06_thermal_gradient": {
        "id": "F06",
        "name": "热梯度与热应力",
        "category": "multiphysics",
        "description": (
            "温度差异引起的热膨胀在被约束时产生热应力。"
            "约束程度越强 (1D, 2D, 3D), 应力放大倍数越高。"
        ),
        "triggers": {
            "problem_types": ["plate_thermal"],
            "required_params": ["temp_hot", "temp_cold", "alpha"],
        },
        "theory": {
            "free_expansion_no_stress": "自由膨胀: σ = 0, ε = α × ΔT",
            "1d_constrained": "σ_1D = E × α × ΔT",
            "3d_full_constrained": "σ_3D = E × α × ΔT / (1 - 2ν)",
            "amplification_3d_over_1d": "σ_3D / σ_1D = 1 / (1 - 2ν) ≈ 2.5 for ν=0.3",
            "reference": "Boley & Weiner, Theory of Thermal Stresses",
        },
        "engineering_check": {
            "compute_theoretical": "σ_theory_3D = E × α × (temp_hot - temp_cold) / (1 - 2ν)",
            "compare_with_simulation": "仿真 max_stress 通常在 0.5-1.0 倍 σ_theory_3D 范围",
            "judgement_rules": {
                "max_stress / σ_1D < 1.5": "近 1D 约束, 平面应力主导",
                "max_stress / σ_1D > 2": "近 3D 全约束, 三轴应力放大",
            },
            "design_recommendations": [
                "降低温差是最直接的方法 (改变工况)",
                "采用低 α 材料 (因瓦合金 α ≈ 1.2e-6, 是钢的 1/10)",
                "改用柔性约束 (允许一个方向自由膨胀, 释放约束)",
                "在结构中设计膨胀节",
            ],
        },
        "interpretation_template": (
            "本次涉及 **热梯度与热应力** 特征:\n"
            "- 温差 ΔT = {delta_T:.0f}°C\n"
            "- 1D 理论应力 σ_1D = E·α·ΔT = {sigma_1d:.0f} MPa\n"
            "- 3D 全约束理论 σ_3D = σ_1D / (1-2ν) = {sigma_3d:.0f} MPa\n"
            "- 仿真值 {sim_stress:.0f} MPa, 与 3D 理论 {ratio:.0%} 接近\n"
            "- {judgement_text}"
        ),
    },

    # --------- F07: 约束端 (固定边界) ---------
    "F07_constrained_edge": {
        "id": "F07",
        "name": "固定约束端",
        "category": "boundary_condition",
        "description": (
            "固定约束 (D, ALL = 0) 在工程上对应"
            "焊接到刚性基座, 但数学上是位移奇异点。"
            "最大应力常出现在约束边附近, 但这是数值伪应力。"
        ),
        "triggers": {
            "problem_types": [
                "plate_with_hole", "l_bracket", "stacked_plates",
                "t_plates", "l_bracket_on_base", "bolted_plates", "plate_thermal"
            ],
        },
        "theory": {
            "saint_venant_principle": (
                "在远离约束边 1-2 倍特征尺寸处, "
                "应力分布与边界细节无关"
            ),
            "singularity_warning": "约束端的角点是应力奇异点, 数值依赖网格",
            "reference": "Timoshenko, Theory of Elasticity, Ch. 4",
        },
        "engineering_check": {
            "check_max_stress_location": (
                "若最大应力点在约束边上 (距边 < 1×mesh_size), "
                "提示可能是数值奇异"
            ),
            "must_disclaim": (
                "约束边的应力数值受网格影响大, "
                "工程评估应取距约束边 1-2 倍特征尺寸处的应力"
            ),
            "design_recommendations": [
                "真实工程很少有完全刚性约束, 可改用弹性基础 (CP/CE 耦合约束)",
                "若约束边是焊接区, 应考虑残余应力 (见 F03)",
                "Saint-Venant 区域内的应力不应作为设计依据",
            ],
        },
        "interpretation_template": (
            "本次涉及 **固定约束端** 特征:\n"
            "{conditional_warning}"
            "- 最大应力位置距约束边 {distance_to_constraint:.1f} mm "
            "({inside_or_outside_saint_venant})\n"
            "- 工程提示: 约束端应力数值依赖网格, 远离约束区的值更可信"
        ),
    },

    # --------- F08: 薄板假设 ---------
    "F08_thin_plate": {
        "id": "F08",
        "name": "薄板假设",
        "category": "modeling_assumption",
        "description": (
            "薄板假设要求板厚远小于面内尺寸, 即 t < min(L,W)/10。"
            "超出此范围, 厚度方向的应力分布不再可忽略, 需要用厚板/实体理论。"
        ),
        "triggers": {
            "problem_types": ["plate_with_hole", "stacked_plates", "t_plates", "plate_thermal"],
        },
        "theory": {
            "thin_plate_criterion": "t / min(L, W) < 1/10  → 薄板, 平面应力适用",
            "moderately_thick": "1/10 < t/min(L,W) < 1/4 → 中厚板, 需考虑剪切变形 (Mindlin)",
            "thick_plate": "t / min(L, W) > 1/4 → 厚板, 平面应力假设失效, 应用 3D 实体",
            "reference": "Reddy, Theory and Analysis of Elastic Plates and Shells",
        },
        "engineering_check": {
            "compute_aspect_ratio": "aspect = min(plate_l, plate_w) / plate_t",
            "judgement_rules": {
                "aspect > 10": "薄板假设有效",
                "4 < aspect < 10": "中厚板, 平面应力略偏差",
                "aspect < 4": "厚板, 平面应力假设失效, 结果存疑",
            },
        },
        "interpretation_template": (
            "本次涉及 **薄板假设** 特征:\n"
            "- 板厚 {plate_t_mm:.1f} mm, 最小面内尺寸 {min_inplane_mm:.0f} mm\n"
            "- 长厚比 {aspect:.1f}, {judgement_text}"
        ),
    },

    # --------- F09: 悬臂梁弯曲 ---------
    "F09_cantilever_bending": {
        "id": "F09",
        "name": "悬臂梁弯曲",
        "category": "load_pattern",
        "description": (
            "L 支架受横向载荷时, 竖直臂表现为悬臂梁, "
            "根部产生最大弯矩, 内侧产生最大拉应力。"
        ),
        "triggers": {
            "problem_types": ["l_bracket", "l_bracket_on_base"],
        },
        "theory": {
            "bending_stress": "σ = M × c / I",
            "max_moment_cantilever": "M_max = F × L (集中力) 或 q×L²/2 (均布)",
            "section_modulus_rect": "W = b × h² / 6 (矩形截面)",
            "tip_deflection": "δ_tip = q × L^4 / (8 × E × I)  (均布载荷)",
            "reference": "Roark's Formulas, Ch. 8 Beams",
        },
        "engineering_check": {
            "compute_theoretical": (
                "对于竖直臂, M = (load_pres × arm_v_h × bracket_depth) × (arm_v_h/2);\n"
                "I = bracket_depth × arm_v_w³ / 12;\n"
                "σ_theory = M × (arm_v_w/2) / I"
            ),
            "compare_simulation": "仿真 max_stress 通常高于纯弯曲理论 (因有拐角应力集中)",
            "design_recommendations": [
                "增大 arm_v_w (竖直臂宽) 是降低应力最有效手段 (σ ∝ 1/arm_v_w²)",
                "增大 bracket_depth (厚度) 线性降低应力 (σ ∝ 1/depth)",
                "加肋板可大幅提升截面模量 W",
            ],
        },
        "interpretation_template": (
            "本次涉及 **悬臂梁弯曲** 特征:\n"
            "- 理论弯曲应力 σ = M·c/I = {sigma_bending:.0f} MPa\n"
            "- 仿真最大应力 {sim_stress:.0f} MPa, "
            "比纯弯曲高 {excess:.0%} (来自拐角应力集中, F02)\n"
            "- 截面模量 W = {section_modulus:.2e} m³"
        ),
    },

    # --------- F10: 网格充分性 ---------
    "F10_mesh_adequacy": {
        "id": "F10",
        "name": "网格充分性",
        "category": "quality_check",
        "description": (
            "网格相对几何特征尺寸应足够细, 否则应力集中、局部弯曲等"
            "细节会被低估。这不是物理特征, 是数值质量指标。"
        ),
        "triggers": {
            "problem_types": [
                "plate_with_hole", "l_bracket", "stacked_plates",
                "t_plates", "l_bracket_on_base", "bolted_plates", "plate_thermal"
            ],
        },
        "theory": {
            "rule_of_thumb_hole": "孔周围至少 16 个圆周单元",
            "rule_of_thumb_thickness": "厚度方向至少 2-3 个单元 (一阶元) 或 1-2 (二阶元)",
            "rule_of_thumb_feature": "网格 < 关键特征尺寸 / 5",
        },
        "engineering_check": {
            "compute_ratios": (
                "对孔: mesh_size / hole_r > 0.3 → 警告\n"
                "对厚度: plate_t / mesh_size < 2 → 警告\n"
                "对拐角: 拐角处 mesh < 臂厚/5 → 充分"
            ),
            "judgement_rules": {
                "ratio < 0.2": "网格充分",
                "0.2 < ratio < 0.5": "网格基本够用",
                "ratio > 0.5": "网格不足, 应力可能低估 10-30%",
            },
        },
        "interpretation_template": (
            "本次 **网格充分性** 检查:\n"
            "- 网格尺寸 {mesh_size_mm:.1f} mm\n"
            "- 关键特征尺寸 {feature_size_mm:.1f} mm\n"
            "- 比值 {ratio:.2f}, {judgement_text}"
        ),
    },
}


# ============================================================
# 公共 API
# ============================================================

def get_feature(feature_id: str) -> dict:
    """按 ID 取一个特征卡; 不存在返回空 dict."""
    return FEATURES.get(feature_id, {})


def get_features_for_problem(problem_type: str) -> list:
    """返回某 problem_type 可能涉及的所有特征 ID 列表."""
    return [
        fid for fid, f in FEATURES.items()
        if problem_type in f.get("triggers", {}).get("problem_types", [])
    ]


def format_for_prompt(max_tokens: int = 3500) -> str:
    """
    把特征知识库序列化成给 LLM 看的简化文本.
    控制长度 (默认 < 3500 tokens) 避免 system prompt 过长.
    """
    lines = ["## 工程特征知识库 (用于仿真结果解读)\n"]
    lines.append(
        "拿到 run_simulation 结果后, 你必须查阅本知识库, "
        "识别本次涉及的特征, 按 engineering_check 做计算, "
        "并按 interpretation_template 输出工程级解读。\n"
    )

    for fid, f in FEATURES.items():
        lines.append(f"\n### {f['name']} ({fid})")
        lines.append(f"**类别**: {f['category']}")
        lines.append(f"**描述**: {f['description']}")

        if f.get("triggers", {}).get("problem_types"):
            pts = ", ".join(f["triggers"]["problem_types"])
            lines.append(f"**适用问题类型**: {pts}")

        # 理论核心 (只要 1-2 条最关键的)
        theory = f.get("theory", {})
        if theory:
            lines.append("**核心理论**:")
            for k, v in list(theory.items())[:3]:
                if k != "reference" and isinstance(v, str):
                    lines.append(f"  - {k}: {v}")

        # 工程判据
        check = f.get("engineering_check", {})
        if check.get("design_recommendations"):
            lines.append("**改进建议示例**:")
            for rec in check["design_recommendations"][:2]:
                lines.append(f"  - {rec}")

        # 解读模板
        if f.get("interpretation_template"):
            lines.append("**输出模板**:")
            lines.append("```")
            lines.append(f["interpretation_template"])
            lines.append("```")

    text = "\n".join(lines)

    # 估算 token (粗略: 1 中文字 ≈ 1 token, 1 英文词 ≈ 1.3 token)
    approx_tokens = len(text) // 2
    if approx_tokens > max_tokens:
        lines.append(f"\n[注: 完整知识库约 {approx_tokens} tokens, 已截断]")

    return text


def list_all_feature_ids() -> list:
    """所有特征 ID 列表, 方便 prompts.py / problems/*.py 引用."""
    return list(FEATURES.keys())


# ============================================================
# 自检 (运行此文件时执行)
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("Features Knowledge Base - Self Check")
    print("=" * 60)
    print(f"特征总数: {len(FEATURES)}")
    print()

    # 1. 检查每张卡的字段完整性
    required_fields = ["id", "name", "category", "description",
                       "triggers", "theory", "engineering_check",
                       "interpretation_template"]
    for fid, f in FEATURES.items():
        missing = [k for k in required_fields if k not in f]
        status = "OK" if not missing else f"缺失字段: {missing}"
        print(f"  {fid}: {status}")

    # 2. 检查每个问题类型有哪些特征
    print("\n按问题类型的特征覆盖:")
    problem_types = [
        "plate_with_hole", "l_bracket", "stacked_plates",
        "t_plates", "l_bracket_on_base", "bolted_plates", "plate_thermal"
    ]
    for pt in problem_types:
        feats = get_features_for_problem(pt)
        print(f"  {pt}: {len(feats)} 个特征 - {[f.split('_')[0] for f in feats]}")

    # 3. 显示生成的 prompt 文本前 500 字符
    print("\n生成的 prompt 文本前 500 字符:")
    text = format_for_prompt()
    print(text[:500])
    print(f"\n... (总长度 {len(text)} 字符, 约 {len(text)//2} tokens)")
