import aiosqlite
import json

DB_PATH = "decisions.db"


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA encoding = 'UTF-8'")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id    INTEGER PRIMARY KEY,
                username   TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS decisions (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL,
                situation  TEXT NOT NULL,
                choice     TEXT NOT NULL,
                score      INTEGER NOT NULL,
                analysis   TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS distortions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                decision_id INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                name        TEXT NOT NULL,
                explanation TEXT,
                FOREIGN KEY (decision_id) REFERENCES decisions(id)
            )
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_distortions_user
            ON distortions(user_id, name)
        """)
        await db.commit()


async def save_decision(
    user_id: int,
    username: str,
    situation: str,
    choice: str,
    score: int,
    analysis: dict
):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO users (user_id, username)
            VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET username = excluded.username
        """, (user_id, username))

        cursor = await db.execute("""
            INSERT INTO decisions (user_id, situation, choice, score, analysis)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, situation, choice, score, json.dumps(analysis, ensure_ascii=False)))
        decision_id = cursor.lastrowid

        for d in analysis.get("distortions", []):
            await db.execute("""
                INSERT INTO distortions (decision_id, user_id, name, explanation)
                VALUES (?, ?, ?, ?)
            """, (decision_id, user_id, d.get("name", ""), d.get("explanation", "")))

        await db.commit()


async def get_user_stats(user_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        row = await db.execute_fetchall("""
            SELECT COUNT(*) as total, AVG(score) as avg_score
            FROM decisions WHERE user_id = ?
        """, (user_id,))
        total     = row[0]["total"] if row else 0
        avg_score = row[0]["avg_score"] or 0.0

        if total == 0:
            return {"total": 0}

        bias_row = await db.execute_fetchall("""
            SELECT name, COUNT(*) as cnt
            FROM distortions
            WHERE user_id = ?
            GROUP BY name
            ORDER BY cnt DESC
            LIMIT 1
        """, (user_id,))
        top_bias       = bias_row[0]["name"] if bias_row else None
        top_bias_count = bias_row[0]["cnt"]  if bias_row else 0

        trend_rows = await db.execute_fetchall("""
            SELECT score FROM decisions
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 10
        """, (user_id,))
        trend = [r["score"] for r in reversed(trend_rows)]

        return {
            "total":          total,
            "avg_score":      avg_score,
            "top_bias":       top_bias,
            "top_bias_count": top_bias_count,
            "trend":          trend,
        }


async def get_user_history(user_id: int, limit: int = 5) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        rows = await db.execute_fetchall("""
            SELECT id, situation, choice, score, created_at
            FROM decisions
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (user_id, limit))

        result = []
        for row in rows:
            bias_rows = await db.execute_fetchall("""
                SELECT name FROM distortions WHERE decision_id = ?
            """, (row["id"],))
            biases = ", ".join(b["name"] for b in bias_rows) if bias_rows else None

            result.append({
                "date":      row["created_at"],
                "situation": row["situation"],
                "choice":    row["choice"],
                "score":     row["score"],
                "biases":    biases,
            })

        return result
