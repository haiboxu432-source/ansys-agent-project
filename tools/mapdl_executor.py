"""
MAPDL 执行器:封装求解器调用
"""
from ansys.mapdl.core import launch_mapdl


ANSYS_PATH = r"E:\ansys2022\ANSYS Inc\v221\ansys\bin\winx64\ANSYS221.exe"


class MAPDLRunner:
    """
    管理 MAPDL 实例的执行器
    
    设计原则: 整个 agent 生命周期内复用同一个 MAPDL 实例,
    避免每次调用都重启 ANSYS(启动慢 20-60 秒)
    """
    
    def __init__(self, exec_file: str = ANSYS_PATH):
        print("正在启动 MAPDL 实例...")
        self.mapdl = launch_mapdl(exec_file=exec_file)
        print(f"MAPDL 启动成功: {self.mapdl.version}")
    
    def run_script(self, apdl_script: str) -> dict:
        """
        执行一段 APDL 脚本
        
        Parameters
        ----------
        apdl_script : str
            完整的 APDL 命令字符串
        
        Returns
        -------
        dict
            包含 status, message, n_nodes, n_elements 等的字典
        """
        try:
            # 每次执行前清空数据库,避免数据残留
            self.mapdl.clear()
            
            # 执行 APDL 脚本(逐行)
            self.mapdl.input_strings(apdl_script)
            
            # 收集模型信息
            return {
                "status": "ok",
                "message": "求解完成",
                "n_nodes": int(self.mapdl.mesh.n_node),
                "n_elements": int(self.mapdl.mesh.n_elem),
            }
        
        except Exception as e:
            return {
                "status": "error",
                "message": str(e),
                "error_type": type(e).__name__,
            }
    
    def get_mapdl(self):
        """返回底层 mapdl 对象,供 result_parser 使用"""
        return self.mapdl
    
    def close(self):
        """关闭 MAPDL,释放 license"""
        if self.mapdl is not None:
            self.mapdl.exit()
            self.mapdl = None


# ----------- 单元测试 -----------
if __name__ == "__main__":
    from apdl_generator import generate_apdl
    
    params = {
        "plate_w": 0.1, "plate_h": 0.06, "plate_t": 0.005,
        "hole_r": 0.005, "hole_x": 0.05, "hole_y": 0.03,
        "e_mod": 2.1e11, "nu": 0.3,
        "load_pres": -1.667e7, "mesh_size": 0.003,
    }
    
    script = generate_apdl("plate_with_hole", params)
    
    runner = MAPDLRunner()
    result = runner.run_script(script)
    print("\n执行结果:")
    for k, v in result.items():
        print(f"  {k}: {v}")
    
    runner.close()