"""
结果提取工具:从 MAPDL 实例提取仿真结果
"""


def extract_results(mapdl) -> dict:
    """
    从已求解的 MAPDL 实例提取关键结果
    
    Parameters
    ----------
    mapdl : ansys.mapdl.core.Mapdl
        已经完成求解的 MAPDL 实例
    
    Returns
    -------
    dict
        包含以下键:
        - max_von_mises: 最大 von Mises 应力 (Pa)
        - min_von_mises: 最小 von Mises 应力 (Pa)
        - max_displacement: 最大位移 (m)
        - max_stress_node: 最大应力所在节点编号
        - max_stress_location: 最大应力节点坐标 (x, y, z)
    """
    # 确保在 POST1 模式
    mapdl.run("/POST1")
    mapdl.set("LAST")
    
    # 提取节点应力
    seqv = mapdl.post_processing.nodal_eqv_stress()
    max_seqv = float(seqv.max())
    min_seqv = float(seqv.min())
    
    # 找到最大应力的节点编号
    import numpy as np
    max_node_idx = int(np.argmax(seqv))
    
    # 节点坐标
    node_coords = mapdl.mesh.nodes
    max_node_loc = node_coords[max_node_idx]
    
    # 节点编号(ANSYS 节点编号从 1 开始,但数组索引从 0)
    node_numbers = mapdl.mesh.nnum
    max_node_num = int(node_numbers[max_node_idx])
    
    # 提取位移
    disp = mapdl.post_processing.nodal_displacement("ALL")
    max_disp = float(disp.max())
    
    return {
        "max_von_mises": max_seqv,
        "max_von_mises_mpa": max_seqv / 1e6,  # 转 MPa 方便阅读
        "min_von_mises": min_seqv,
        "max_displacement": max_disp,
        "max_displacement_um": max_disp * 1e6,  # 转 μm
        "max_stress_node": max_node_num,
        "max_stress_location": {
            "x": float(max_node_loc[0]),
            "y": float(max_node_loc[1]),
            "z": float(max_node_loc[2]),
        },
    }