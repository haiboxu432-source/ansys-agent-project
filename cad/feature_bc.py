"""
============================================================
真实 CAD 件: 几何特征提取 + 自动分类 + 边界条件规划
============================================================

把"真实 CAD 件智能识别施加位置"做成可复用的纯几何分析模块
(不依赖 ANSYS, 只依赖 gmsh)。这是规则件方向四(特征识别)在真实件上的延伸。

主要接口:
    extract_features(step_path)      -> 提取所有面的结构化特征清单
    classify_holes(features, bbox)   -> 把圆柱面(孔)分类为 受载/固定/其他
    plan_bc(step_path)               -> 一步到位: STEP -> BC 规划 (给求解器用)

设计原则: 几何识别由确定性规则负责, 阈值尽量自适应(按零件自身尺寸归一),
避免写死绝对值(如"直径>40mm"), 以提升对不同零件的鲁棒性。
"""
from typing import List, Dict, Any


def extract_features(step_path: str) -> List[Dict[str, Any]]:
    """
    用 gmsh 解析 STEP, 提取每个面的结构化特征。

    Returns
    -------
    list[dict], 每个 dict:
        {volu, face, type('Plane'/'Cylinder'), center[x,y,z],
         area, est_diameter(仅圆柱面), bbox_dims(仅圆柱面)}
    """
    import gmsh
    gmsh.initialize()
    try:
        gmsh.open(step_path)
        gmsh.model.occ.synchronize()

        features = []
        for (vdim, vtag) in gmsh.model.getEntities(3):
            faces = gmsh.model.getBoundary([(vdim, vtag)], oriented=False)
            for (fdim, ftag) in faces:
                ftag = abs(ftag)
                ftype = gmsh.model.getType(fdim, ftag)
                center = gmsh.model.occ.getCenterOfMass(2, ftag)
                area = gmsh.model.occ.getMass(2, ftag)
                rec = {
                    "volu": vtag, "face": ftag, "type": ftype,
                    "center": [round(v, 2) for v in center],
                    "area": round(area, 1),
                }
                if ftype == "Cylinder":
                    bb = gmsh.model.getBoundingBox(fdim, ftag)
                    dx, dy, dz = bb[3]-bb[0], bb[4]-bb[1], bb[5]-bb[2]
                    dims = sorted([dx, dy, dz])
                    rec["est_diameter"] = round(dims[1], 1)  # 中间跨度≈直径
                    rec["bbox_dims"] = [round(dx, 1), round(dy, 1), round(dz, 1)]
                features.append(rec)
        return features
    finally:
        gmsh.finalize()


def get_bbox(step_path: str) -> List[float]:
    """返回整体包围盒 [xmin,ymin,zmin,xmax,ymax,zmax] (mm)。"""
    import gmsh
    gmsh.initialize()
    try:
        gmsh.open(step_path)
        bb = gmsh.model.getBoundingBox(-1, -1)
        return [round(v, 2) for v in bb]
    finally:
        gmsh.finalize()


def classify_holes(features: List[Dict], bbox: List[float],
                   big_ratio: float = 0.6, small_ratio: float = 0.4) -> Dict[str, List]:
    """
    把圆柱面(孔)按"直径相对大小 + 位置"自动分类工程角色。

    自适应阈值 (不写死绝对 mm):
      - 受载销孔: 直径 >= big_ratio * 最大孔径, 且在零件远端(Y 最负侧 1/4 区)
      - 固定安装孔: 直径 <= small_ratio * 最大孔径, 且在顶面(Z 最大侧)
      - 其余: other (不施加 BC)

    Parameters
    ----------
    big_ratio / small_ratio : 大孔/小孔判定相对阈值 (相对最大孔径)

    Returns
    -------
    {"load_holes":[...], "fix_holes":[...], "other":[...], "max_diameter":float}
    """
    xmin, ymin, zmin, xmax, ymax, zmax = bbox
    cyls = [f for f in features if f["type"] == "Cylinder"]
    if not cyls:
        return {"load_holes": [], "fix_holes": [], "other": [], "max_diameter": 0}

    max_d = max(f.get("est_diameter", 0) for f in cyls)
    y_far_band = ymin + (ymax - ymin) * 0.25   # 远端 1/4 区
    z_top_band = zmax - (zmax - zmin) * 0.10    # 顶面 10% 区

    load, fix, other = [], [], []
    for f in cyls:
        d = f.get("est_diameter", 0)
        cx, cy, cz = f["center"]
        if d >= big_ratio * max_d and cy <= y_far_band:
            load.append(f)
        elif d <= small_ratio * max_d and cz >= z_top_band:
            fix.append(f)
        else:
            other.append(f)
    return {"load_holes": load, "fix_holes": fix, "other": other, "max_diameter": max_d}


def plan_bc(step_path: str) -> Dict[str, Any]:
    """
    一步到位: STEP -> 边界条件规划。供求解器直接消费。

    Returns
    -------
    {
      "bbox": [...],
      "load_holes": [...], "fix_holes": [...],
      "load_center_y": float,   # 受载孔的代表性 Y 坐标 (选节点用)
      "fix_z_top": float,       # 固定区顶面 Z (选节点用)
      "summary": str,
    }
    """
    feats = extract_features(step_path)
    bbox = get_bbox(step_path)
    cls = classify_holes(feats, bbox)

    load_y = cls["load_holes"][0]["center"][1] if cls["load_holes"] else bbox[1]
    fix_z = bbox[5]  # 顶面

    summary = (f"识别到 {len(cls['load_holes'])} 个受载销孔(直径≈{cls['max_diameter']}mm), "
               f"{len(cls['fix_holes'])} 个固定安装孔; 其余 {len(cls['other'])} 个孔不施加 BC。")

    return {
        "bbox": bbox,
        "load_holes": cls["load_holes"],
        "fix_holes": cls["fix_holes"],
        "other_holes": cls["other"],
        "load_center_y": load_y,
        "fix_z_top": fix_z,
        "max_diameter": cls["max_diameter"],
        "summary": summary,
    }


if __name__ == "__main__":
    import sys
    step = sys.argv[1] if len(sys.argv) > 1 else r"E:\ansys-agent-project\t\bracket.step"
    plan = plan_bc(step)
    print(plan["summary"])
    print(f"\n包围盒: {plan['bbox']}")
    print(f"受载孔代表 Y = {plan['load_center_y']}, 固定区顶面 Z = {plan['fix_z_top']}")
    print(f"\n受载销孔:")
    for h in plan["load_holes"]:
        print(f"  V{h['volu']} A{h['face']}: 中心={h['center']}, 直径={h['est_diameter']}mm")
    print(f"\n固定安装孔:")
    for h in plan["fix_holes"]:
        print(f"  V{h['volu']} A{h['face']}: 中心={h['center']}, 直径={h['est_diameter']}mm")
