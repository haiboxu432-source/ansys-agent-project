"""
案例知识库 (Day 7 核心 3)

用 SQLite 存储所有历史仿真案例,实现任务书的"知识沉淀"加分项。

设计要点:
  - 自动入库:每次 run_simulation 完成后自动保存(用户无感)
  - 单例模式:整个进程共享一个数据库连接和文件
  - check_same_thread=False:Streamlit 跨线程访问 OK
  - 简易相似度检索:为后续"复用历史方案"打基础
"""
import sqlite3
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional


DB_PATH = Path(__file__).parent / "cases.db"


class CaseDB:
    """案例库单例"""
    _instance = None

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self.conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        self._init_table()
        # AgentSession 每次 chat 前会更新这个字段,供 save_case 使用
        self.current_user_query: str = ""

    def _init_table(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                user_query TEXT,
                params_json TEXT NOT NULL,
                max_stress REAL,
                max_displacement REAL,
                stress_location TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_created ON cases(created_at DESC);
        """)
        self.conn.commit()

    def save_case(
        self,
        params: dict,
        max_stress: float,
        max_displacement: float,
        stress_location: str = "",
        user_query: str = "",
    ) -> int:
        """保存一个新案例, 返回自增 ID"""
        cur = self.conn.execute(
            """INSERT INTO cases
               (created_at, user_query, params_json,
                max_stress, max_displacement, stress_location)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                user_query or self.current_user_query or "",
                json.dumps(params, ensure_ascii=False),
                max_stress,
                max_displacement,
                stress_location,
            )
        )
        self.conn.commit()
        return cur.lastrowid

    def list_cases(self, limit: int = 50) -> List[Dict]:
        """列出最近 N 个案例, 已格式化为人类友好的表格"""
        rows = self.conn.execute(
            """SELECT id, created_at, user_query, params_json,
                      max_stress, max_displacement, stress_location
               FROM cases ORDER BY id DESC LIMIT ?""",
            (limit,)
        ).fetchall()

        return [
            {
                "ID": row[0],
                "时间": row[1],
                "需求": (row[2] or "")[:25],
                "孔径(mm)":  _extract(row[3], "hole_r", 1000),
                "孔位X(mm)": _extract(row[3], "hole_x", 1000),
                "孔位Y(mm)": _extract(row[3], "hole_y", 1000),
                "载荷(MPa)": _extract(row[3], "load_pres", -1e-6),
                "最大应力(MPa)": round(row[4], 2) if row[4] is not None else None,
                "最大位移(μm)": round(row[5], 2) if row[5] is not None else None,
            }
            for row in rows
        ]

    def search_similar(self, params: dict, tol: float = 0.1) -> Optional[Dict]:
        """简易相似度检索: 数值参数相对偏差 < tol 视为相似, 返回最早的一个"""
        rows = self.conn.execute(
            "SELECT id, created_at, user_query, params_json, "
            "max_stress, max_displacement FROM cases ORDER BY id ASC"
        ).fetchall()

        for row in rows:
            stored = json.loads(row[3])
            if self._params_similar(params, stored, tol):
                return {
                    "id": row[0],
                    "created_at": row[1],
                    "user_query": row[2],
                    "params": stored,
                    "max_stress": row[4],
                    "max_displacement": row[5],
                }
        return None

    def _params_similar(self, a: dict, b: dict, tol: float) -> bool:
        common = set(a.keys()) & set(b.keys())
        if not common:
            return False
        for k in common:
            va, vb = a.get(k), b.get(k)
            if not isinstance(va, (int, float)) or not isinstance(vb, (int, float)):
                continue
            if vb == 0:
                if va != 0:
                    return False
                continue
            if abs((va - vb) / vb) > tol:
                return False
        return True

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]


def _extract(params_json: str, key: str, scale: float = 1.0):
    """从 JSON 字符串里取一个参数并缩放 (米→毫米需要 *1000)"""
    try:
        d = json.loads(params_json)
        v = d.get(key)
        if v is None:
            return None
        return round(v * scale, 3)
    except Exception:
        return None
