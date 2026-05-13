from ansys.mapdl.core import launch_mapdl

# 你的 ANSYS 是 2022 R1，对应版本号 v221
mapdl = launch_mapdl(
    exec_file=r"E:\ansys2022\ANSYS Inc\v221\ansys\bin\winx64\ANSYS221.exe"
)

print("=" * 50)
print(mapdl)
print("=" * 50)

# 进入预处理器，建两个关键点
mapdl.prep7()
mapdl.k(1, 0, 0)
mapdl.k(2, 1, 0)
print(mapdl.klist())

# 退出
mapdl.exit()
print("\n✅ PyMAPDL 测试通过！环境就绪。")