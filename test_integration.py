"""
端到端集成测试 (不依赖 ANSYS):
验证 get_bc_zones -> build_bc_commands -> 模板占位符 全链路通畅,
且生成的 APDL 没有残留未填充的 {占位符}。
"""
import sys, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from tools.apdl_generator import generate_apdl
from tools.bc_resolver import (
    build_bbox_probe, build_bc_check_init, build_bc_commands,
    build_rigid_body_check,
)
from problems.plate_with_hole import PlateWithHole
from problems.l_bracket_on_base import LBracketOnBase


def check_no_unfilled(name, script):
    """检查 APDL 里没有残留 {xxx} 占位符。"""
    leftover = re.findall(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}", script)
    if leftover:
        print(f"  ❌ {name}: 残留未填充占位符 {set(leftover)}")
        return False
    print(f"  ✅ {name}: 无残留占位符")
    return True


def build_single(template, params):
    """复刻 agent_loop 单零件 BC 注入逻辑。"""
    dim = template.bc_dim
    mesh = params.get("mesh_size")
    zones = template.get_bc_zones(params)
    params["bbox_probe"] = build_bbox_probe(dim) + "\n" + build_bc_check_init()
    params["bc_commands"] = (
        build_bc_commands(zones, dim=dim, mesh_size=mesh)
        + "\n" + build_rigid_body_check(dim)
    )
    params["refinement_commands"] = "! (测试: 无加密)"
    return template.generate_apdl(params)


def build_assembly(template, params):
    """复刻 agent_loop 装配体 BC 注入逻辑。"""
    dim = template.bc_dim
    mesh = params.get("mesh_size")
    split = template.get_bc_zones_split(params)
    prep_zones, ls2_zones = split["prep"], split["ls2"]
    params["bbox_probe"] = "! (并入 bc_prep)"
    params["bc_prep"] = (
        build_bbox_probe(dim) + "\n" + build_bc_check_init() + "\n"
        + build_bc_commands(prep_zones, dim=dim, mesh_size=mesh)
        + "\n" + build_rigid_body_check(dim)
    )
    params["bc_ls2"] = build_bc_commands(ls2_zones, dim=dim, mesh_size=mesh)
    params["refinement_commands"] = "! (测试: 无加密)"
    return template.generate_apdl(params)


if __name__ == "__main__":
    ok = True

    print("===== 测试 A: 含孔板 (单零件, 默认左固定右拉) =====")
    t = PlateWithHole()
    p = t.merge_params({})
    s = build_single(t, p)
    ok &= check_no_unfilled("plate_with_hole", s)
    assert "_BBXMIN" in s, "缺包围盒探测"
    assert "DL,ALL,,ALL,0" in s, "缺固定约束"
    assert "SFL,ALL,PRES" in s, "缺压力载荷"
    assert "_BC_FAIL = 0" in s, "缺自检初始化"
    print("  ✅ 含包围盒探测 / 固定 / 载荷 / 自检")

    print("\n===== 测试 B: 含孔板改换施加位置 (上边固定, 下边受拉) =====")
    p2 = t.merge_params({"fix_face": "y_max", "load_face": "y_min"})
    s2 = build_single(t, p2)
    ok &= check_no_unfilled("plate_with_hole(改位置)", s2)
    assert "_BBYMAX" in s2 and "_BBYMIN" in s2, "改面后未引用 Y 包围盒"
    print("  ✅ 方位 token 成功改变施加位置 (X→Y)")

    print("\n===== 测试 C: L支架+底板 (装配体, 分 loadstep) =====")
    t3 = LBracketOnBase()
    p3 = t3.merge_params({})
    s3 = build_assembly(t3, p3)
    ok &= check_no_unfilled("l_bracket_on_base", s3)
    assert "VSEL,S,VOLU,,1" in s3, "prep 段缺 1 号体(底板)选择"
    assert "VSEL,S,VOLU,,3" in s3, "ls2 段缺 3 号体(竖直臂)选择"
    assert "_BBZMIN" in s3, "缺 Z 包围盒探测"
    assert "D,ALL,ALL,0" in s3, "缺固定约束"
    assert "SFA,ALL,,PRES" in s3, "缺面压力载荷"
    # 关键: loadstep1 内部面预压必须仍保留 (写死的 clamp_pres)
    assert "{clamp_pres}".format(clamp_pres=p3["clamp_pres"]) in s3 \
        or str(p3["clamp_pres"]) in s3, "loadstep1 内部面预压丢失!"
    print("  ✅ prep/ls2 分段 / volu 消歧 / 内部面预压保留")

    print("\n===== 测试 D: 装配体施加顺序检查 (固定在推力之前) =====")
    idx_fix = s3.index("D,ALL,ALL,0")
    idx_push = s3.index("SFA,ALL,,PRES,%s" % p3["load_pres"]) \
        if ("SFA,ALL,,PRES,%s" % p3["load_pres"]) in s3 else s3.rindex("SFA")
    assert idx_fix < idx_push, "固定约束应在 loadstep2 推力之前"
    print("  ✅ 固定约束先于推力施加 (loadstep 顺序正确)")

    print("\n" + "=" * 50)
    print("全部通过 ✅" if ok else "存在失败 ❌")
    print("=" * 50)
