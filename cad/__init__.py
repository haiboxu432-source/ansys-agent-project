"""
真实 CAD 件 (STEP) 仿真模块。

把"从真实 CAD 文件到应力求解"的全自动链路封装为可复用接口:
  - 几何特征提取与分类 (feature_bc)
  - STEP -> 网格 -> CDB -> 求解 全流程 (step_pipeline)

与规则件的几何感知 (方向一/三/四) 共享同一设计思想:
  语义/特征 -> 坐标 -> 选择 -> 自检。
"""
from cad.feature_bc import extract_features, classify_holes, plan_bc, get_bbox
from cad.step_pipeline import (
    step_to_cdb, solve_cad, save_stress_plot, save_stress_3d_html,
    run_step_simulation, run_step_simulation_with_mapdl,
)

__all__ = [
    "extract_features", "classify_holes", "plan_bc", "get_bbox",
    "step_to_cdb", "solve_cad", "save_stress_plot", "save_stress_3d_html",
    "run_step_simulation", "run_step_simulation_with_mapdl",
]
