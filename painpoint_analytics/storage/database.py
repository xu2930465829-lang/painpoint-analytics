"""
数据库层 — SQLite 存储管理
支持项目、原始评论、痛点、线索的 CRUD 操作
"""
import sqlite3
import os
import math
from typing import List, Optional, Dict, Any
from datetime import datetime
from ..config import settings
from ..schema import RawComment, PainPoint, ScoredPainPoint, LEAD_STATUS


class Database:
    """数据库管理器 — WAL模式，自动建表，线程安全"""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or settings.DATABASE_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_tables()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_tables(self):
        """初始化所有表（幂等）"""
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    category TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    client_name TEXT DEFAULT '',
                    status TEXT DEFAULT 'active',
                    created_at TEXT DEFAULT (datetime('now','localtime')),
                    updated_at TEXT DEFAULT (datetime('now','localtime'))
                );

                CREATE TABLE IF NOT EXISTS raw_comments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    source TEXT DEFAULT '',
                    platform TEXT DEFAULT 'unknown',
                    content TEXT NOT NULL,
                    likes INTEGER DEFAULT 0,
                    replies INTEGER DEFAULT 0,
                    timestamp TEXT DEFAULT '',
                    url_hash TEXT DEFAULT '',
                    is_valid INTEGER DEFAULT 1,
                    created_at TEXT DEFAULT (datetime('now','localtime')),
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS pain_points (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    comment_id INTEGER NOT NULL,
                    raw_text TEXT NOT NULL,
                    dimension TEXT NOT NULL,
                    emotion_score INTEGER NOT NULL CHECK(emotion_score IN (1,2,3)),
                    specific_scenario TEXT DEFAULT '',
                    expectation_gap TEXT DEFAULT '',
                    status TEXT DEFAULT 'analyzed',
                    created_at TEXT DEFAULT (datetime('now','localtime')),
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                    FOREIGN KEY (comment_id) REFERENCES raw_comments(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS leads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    company_name TEXT NOT NULL,
                    contact_channel TEXT DEFAULT '',
                    contact_value TEXT DEFAULT '',
                    lead_source TEXT DEFAULT '',
                    status TEXT DEFAULT 'new',
                    first_contact TEXT DEFAULT '',
                    last_contact TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    project_id INTEGER,
                    estimated_value REAL DEFAULT 0,
                    created_at TEXT DEFAULT (datetime('now','localtime')),
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_raw_comments_project ON raw_comments(project_id);
                CREATE INDEX IF NOT EXISTS idx_raw_comments_url_hash ON raw_comments(url_hash);
                CREATE INDEX IF NOT EXISTS idx_pain_points_project ON pain_points(project_id);
                CREATE INDEX IF NOT EXISTS idx_pain_points_dimension ON pain_points(dimension);
                CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
            """)

    # ==================== 项目管理 ====================

    def create_project(self, name: str, category: str = "",
                       description: str = "", client_name: str = "") -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO projects (name, category, description, client_name) VALUES (?, ?, ?, ?)",
                (name, category, description, client_name)
            )
            conn.commit()
            return cur.lastrowid

    def get_project(self, project_id: int) -> Optional[Dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_projects(self) -> List[Dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM projects ORDER BY created_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def update_project(self, project_id: int, **kwargs) -> bool:
        allowed = {"name", "category", "description", "client_name", "status"}
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates:
            return False
        updates["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        set_clause = ", ".join(f"{k}=?" for k in updates)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE projects SET {set_clause} WHERE id=?",
                (*updates.values(), project_id)
            )
            conn.commit()
            return conn.total_changes > 0

    def delete_project(self, project_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM projects WHERE id=?", (project_id,))
            conn.commit()
            return conn.total_changes > 0

    def get_project_stats(self, project_id: int) -> Dict:
        """获取项目统计摘要"""
        with self._connect() as conn:
            total_comments = conn.execute(
                "SELECT COUNT(*) FROM raw_comments WHERE project_id=?", (project_id,)
            ).fetchone()[0]
            valid_comments = conn.execute(
                "SELECT COUNT(*) FROM raw_comments WHERE project_id=? AND is_valid=1", (project_id,)
            ).fetchone()[0]
            total_pains = conn.execute(
                "SELECT COUNT(*) FROM pain_points WHERE project_id=?", (project_id,)
            ).fetchone()[0]
            dims = conn.execute(
                """SELECT dimension, COUNT(*) as cnt
                   FROM pain_points WHERE project_id=?
                   GROUP BY dimension ORDER BY cnt DESC""",
                (project_id,)
            ).fetchall()
            return {
                "total_comments": total_comments,
                "valid_comments": valid_comments,
                "total_pain_points": total_pains,
                "dimension_distribution": [dict(r) for r in dims],
            }

    # ==================== 评论管理 ====================

    def import_comments(self, project_id: int, comments: List[RawComment]) -> int:
        """批量导入评论，自动去重（基于 url_hash）"""
        imported = 0
        with self._connect() as conn:
            existing = set(
                r[0] for r in conn.execute(
                    "SELECT url_hash FROM raw_comments WHERE project_id=? AND url_hash!=''",
                    (project_id,)
                ).fetchall()
            )
            for c in comments:
                h = c.url_hash
                if h and h in existing:
                    continue
                conn.execute(
                    """INSERT INTO raw_comments
                       (project_id, source, platform, content, likes, replies, timestamp, url_hash)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (project_id, c.source, c.platform, c.content.strip(),
                     c.likes, c.replies, c.timestamp or "", h)
                )
                if h:
                    existing.add(h)
                imported += 1
            conn.commit()
        return imported

    def get_comments(self, project_id: int, limit: int = 200, offset: int = 0,
                     valid_only: bool = True) -> List[Dict]:
        with self._connect() as conn:
            vc = "AND is_valid=1" if valid_only else ""
            rows = conn.execute(
                f"SELECT * FROM raw_comments WHERE project_id=? {vc} ORDER BY likes DESC LIMIT ? OFFSET ?",
                (project_id, limit, offset)
            ).fetchall()
            return [dict(r) for r in rows]

    def count_comments(self, project_id: int, valid_only: bool = True) -> int:
        with self._connect() as conn:
            vc = "AND is_valid=1" if valid_only else ""
            return conn.execute(
                f"SELECT COUNT(*) FROM raw_comments WHERE project_id=? {vc}",
                (project_id,)
            ).fetchone()[0]

    def delete_comment(self, comment_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM raw_comments WHERE id=?", (comment_id,))
            conn.commit()
            return conn.total_changes > 0

    # ==================== 痛点管理 ====================

    def save_pain_points(self, project_id: int, pain_points: List[PainPoint]) -> int:
        """批量保存痛点"""
        saved = 0
        with self._connect() as conn:
            for p in pain_points:
                conn.execute(
                    """INSERT INTO pain_points
                       (project_id, comment_id, raw_text, dimension, emotion_score,
                        specific_scenario, expectation_gap)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (project_id, p.comment_id, p.raw_text, p.dimension,
                     p.emotion_score, p.specific_scenario, p.expectation_gap)
                )
                saved += 1
            conn.commit()
        return saved

    def get_pain_points(self, project_id: int, dimension: Optional[str] = None) -> List[Dict]:
        with self._connect() as conn:
            if dimension:
                rows = conn.execute(
                    "SELECT * FROM pain_points WHERE project_id=? AND dimension=? ORDER BY emotion_score DESC",
                    (project_id, dimension)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM pain_points WHERE project_id=? ORDER BY emotion_score DESC",
                    (project_id,)
                ).fetchall()
            return [dict(r) for r in rows]

    def get_aggregated_pain_points(self, project_id: int,
                                   total_comments: int) -> List[ScoredPainPoint]:
        """
        获取聚合后的痛点评分
        - 按 dimension + raw_text 聚合
        - 计算共鸣指数、置信度、优先级
        """
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT
                    pp.dimension,
                    pp.raw_text,
                    COUNT(*) as frequency,
                    SUM(rc.likes) as total_likes,
                    SUM(rc.replies) as total_replies,
                    AVG(pp.emotion_score) as avg_emotion
                FROM pain_points pp
                JOIN raw_comments rc ON pp.comment_id = rc.id
                WHERE pp.project_id = ?
                GROUP BY pp.dimension, pp.raw_text
                ORDER BY frequency DESC, total_likes DESC
            """, (project_id,)).fetchall()

            # 获取样本原声
            samples = conn.execute("""
                SELECT pp.dimension, pp.raw_text, pp.specific_scenario
                FROM pain_points pp
                WHERE pp.project_id = ?
                ORDER BY pp.emotion_score DESC
            """, (project_id,)).fetchall()

            sample_map: Dict[str, list] = {}
            scenario_map: Dict[str, list] = {}
            for s in samples:
                key = f"{s['dimension']}:{s['raw_text']}"
                if key not in sample_map:
                    sample_map[key] = []
                    scenario_map[key] = []
                if len(sample_map[key]) < 3:
                    sample_map[key].append(s['raw_text'])
                    if s['specific_scenario']:
                        scenario_map[key].append(s['specific_scenario'])

            results = []
            for r in rows:
                key = f"{r['dimension']}:{r['raw_text']}"
                sp = ScoredPainPoint(
                    dimension=r['dimension'],
                    pain_description=r['raw_text'],
                    frequency=r['frequency'],
                    total_likes=r['total_likes'] or 0,
                    total_replies=r['total_replies'] or 0,
                    avg_emotion=round(float(r['avg_emotion']), 2),
                    sample_quotes=sample_map.get(key, []),
                    specific_scenarios=scenario_map.get(key, []),
                )
                sp.resonance_score = resonance_formula(
                    likes=sp.total_likes,
                    replies=sp.total_replies,
                    emotion=sp.avg_emotion,
                )
                sp.confidence = min(sp.frequency / max(total_comments, 1) * 100, 100.0)
                sp.priority_score = round(sp.resonance_score * sp.confidence / 100, 2)
                results.append(sp)

            results.sort(key=lambda x: x.priority_score, reverse=True)
            return results

    # ==================== 线索管理 ====================

    def create_lead(self, company_name: str,
                    contact_channel: str = "",
                    contact_value: str = "",
                    lead_source: str = "",
                    project_id: Optional[int] = None,
                    estimated_value: float = 0.0) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """INSERT INTO leads
                   (company_name, contact_channel, contact_value, lead_source,
                    project_id, estimated_value)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (company_name, contact_channel, contact_value, lead_source,
                 project_id, estimated_value)
            )
            conn.commit()
            return cur.lastrowid

    def update_lead_status(self, lead_id: int, status: str, notes: str = "") -> bool:
        if status not in LEAD_STATUS:
            raise ValueError(f"无效的线索状态: {status}，可选: {LEAD_STATUS}")
        with self._connect() as conn:
            conn.execute(
                """UPDATE leads
                   SET status=?, last_contact=datetime('now','localtime'), notes=notes||?
                   WHERE id=?""",
                (status, f"\n{notes}" if notes else "", lead_id)
            )
            conn.commit()
            return conn.total_changes > 0

    def list_leads(self, status: Optional[str] = None) -> List[Dict]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM leads WHERE status=? ORDER BY created_at DESC",
                    (status,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM leads ORDER BY created_at DESC"
                ).fetchall()
            return [dict(r) for r in rows]

    def get_lead_funnel(self) -> Dict[str, int]:
        """线索转化漏斗统计"""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM leads GROUP BY status"
            ).fetchall()
            return {r["status"]: r["cnt"] for r in rows}


# ============================================
# 共鸣权重计算公式（核心算法）
# ============================================

def resonance_formula(likes: int, replies: int, emotion: float) -> float:
    """
    共鸣指数(R) = ln(点赞数 + 回复数 + 1) × 情绪系数(e)

    情绪系数:
      avg∈[1.0, 1.5) → 0.5 (轻微吐槽)
      avg∈[1.5, 2.5) → 1.0 (明显不满)
      avg∈[2.5, 3.0] → 2.0 (强烈愤怒)
    """
    engagement = likes + replies
    log_engagement = math.log(max(engagement, 0) + 1)

    if emotion >= 2.5:
        coeff = 2.0
    elif emotion >= 1.5:
        coeff = 1.0
    else:
        coeff = 0.5

    return round(log_engagement * coeff, 2)
