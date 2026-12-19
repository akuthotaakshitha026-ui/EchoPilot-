import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator


DATABASE_PATH = Path(__file__).parent / "data" / "echopilot.db"


@contextmanager
def _connect(
    database_path: str | Path = DATABASE_PATH,
) -> Generator[sqlite3.Connection, None, None]:
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db(database_path: str | Path = DATABASE_PATH) -> None:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS clients (
                id TEXT PRIMARY KEY,
                bank_id TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                industry TEXT NOT NULL,
                description TEXT NOT NULL,
                brand_voice TEXT NOT NULL,
                target_audience TEXT NOT NULL,
                marketing_goals TEXT NOT NULL,
                profile_memory_synced INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS campaigns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT NOT NULL REFERENCES clients(id),
                name TEXT NOT NULL,
                channel TEXT NOT NULL,
                objective TEXT NOT NULL,
                content_summary TEXT NOT NULL,
                performance_observations TEXT NOT NULL,
                campaign_date TEXT NOT NULL,
                memory_synced INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT NOT NULL REFERENCES clients(id),
                kind TEXT NOT NULL DEFAULT 'strategy',
                brief TEXT NOT NULL,
                response TEXT NOT NULL,
                recalled_memories TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT NOT NULL REFERENCES clients(id),
                recommendation_id INTEGER NOT NULL REFERENCES recommendations(id),
                rating TEXT NOT NULL,
                comments TEXT NOT NULL,
                memory_synced INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        client_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(clients)")
        }
        if "profile_memory_synced" not in client_columns:
            connection.execute(
                """
                ALTER TABLE clients
                ADD COLUMN profile_memory_synced INTEGER NOT NULL DEFAULT 0
                """
            )
        recommendation_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(recommendations)")
        }
        if "kind" not in recommendation_columns:
            connection.execute(
                """
                ALTER TABLE recommendations
                ADD COLUMN kind TEXT NOT NULL DEFAULT 'strategy'
                """
            )


def add_client(
    *,
    client_id: str,
    bank_id: str,
    name: str,
    industry: str,
    description: str,
    brand_voice: str,
    target_audience: str,
    marketing_goals: str,
    database_path: str | Path = DATABASE_PATH,
) -> None:
    with _connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO clients (
                id, bank_id, name, industry, description, brand_voice,
                target_audience, marketing_goals
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                client_id,
                bank_id,
                name,
                industry,
                description,
                brand_voice,
                target_audience,
                marketing_goals,
            ),
        )


def list_clients(database_path: str | Path = DATABASE_PATH) -> list[dict[str, Any]]:
    with _connect(database_path) as connection:
        rows = connection.execute(
            "SELECT * FROM clients ORDER BY name COLLATE NOCASE"
        ).fetchall()
    return [dict(row) for row in rows]


def get_client(client_id: str, database_path: str | Path = DATABASE_PATH) -> dict[str, Any] | None:
    with _connect(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM clients WHERE id = ?", (client_id,)
        ).fetchone()
    return dict(row) if row else None


def mark_client_profile_synced(
    client_id: str,
    database_path: str | Path = DATABASE_PATH,
) -> None:
    with _connect(database_path) as connection:
        connection.execute(
            "UPDATE clients SET profile_memory_synced = 1 WHERE id = ?",
            (client_id,),
        )


def add_campaign(
    *,
    client_id: str,
    name: str,
    channel: str,
    objective: str,
    content_summary: str,
    performance_observations: str,
    campaign_date: str,
    database_path: str | Path = DATABASE_PATH,
) -> int:
    with _connect(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO campaigns (
                client_id, name, channel, objective, content_summary,
                performance_observations, campaign_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                client_id,
                name,
                channel,
                objective,
                content_summary,
                performance_observations,
                campaign_date,
            ),
        )
        return int(cursor.lastrowid)


def list_campaigns(
    client_id: str | None = None,
    database_path: str | Path = DATABASE_PATH,
) -> list[dict[str, Any]]:
    query = "SELECT * FROM campaigns"
    parameters: tuple[str, ...] = ()
    if client_id is not None:
        query += " WHERE client_id = ?"
        parameters = (client_id,)
    query += " ORDER BY campaign_date DESC, id DESC"
    with _connect(database_path) as connection:
        rows = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in rows]


def mark_campaign_synced(
    campaign_id: int,
    database_path: str | Path = DATABASE_PATH,
) -> None:
    with _connect(database_path) as connection:
        connection.execute(
            "UPDATE campaigns SET memory_synced = 1 WHERE id = ?", (campaign_id,)
        )


def add_recommendation(
    *,
    client_id: str,
    brief: str,
    response: str,
    recalled_memories: str,
    kind: str = "strategy",
    database_path: str | Path = DATABASE_PATH,
) -> int:
    with _connect(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO recommendations (
                client_id, kind, brief, response, recalled_memories
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (client_id, kind, brief, response, recalled_memories),
        )
        return int(cursor.lastrowid)


def list_recommendations(
    client_id: str | None = None,
    database_path: str | Path = DATABASE_PATH,
    kind: str | None = None,
) -> list[dict[str, Any]]:
    query = """
        SELECT recommendations.*, clients.name AS client_name
        FROM recommendations
        JOIN clients ON clients.id = recommendations.client_id
    """
    conditions: list[str] = []
    parameters: list[str] = []
    if client_id is not None:
        conditions.append("recommendations.client_id = ?")
        parameters.append(client_id)
    if kind is not None:
        conditions.append("recommendations.kind = ?")
        parameters.append(kind)
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY recommendations.id DESC"
    with _connect(database_path) as connection:
        rows = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in rows]


def add_feedback(
    *,
    client_id: str,
    recommendation_id: int,
    rating: str,
    comments: str,
    database_path: str | Path = DATABASE_PATH,
) -> int:
    with _connect(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO feedback (client_id, recommendation_id, rating, comments)
            VALUES (?, ?, ?, ?)
            """,
            (client_id, recommendation_id, rating, comments),
        )
        return int(cursor.lastrowid)


def list_feedback(
    client_id: str | None = None,
    unsynced_only: bool = False,
    database_path: str | Path = DATABASE_PATH,
) -> list[dict[str, Any]]:
    query = """
        SELECT feedback.*, recommendations.brief, recommendations.response,
               clients.name AS client_name
        FROM feedback
        JOIN recommendations ON recommendations.id = feedback.recommendation_id
        JOIN clients ON clients.id = feedback.client_id
    """
    conditions: list[str] = []
    parameters: list[str] = []
    if client_id is not None:
        conditions.append("feedback.client_id = ?")
        parameters.append(client_id)
    if unsynced_only:
        conditions.append("feedback.memory_synced = 0")
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY feedback.id DESC"
    with _connect(database_path) as connection:
        rows = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in rows]


def mark_feedback_synced(
    feedback_id: int,
    database_path: str | Path = DATABASE_PATH,
) -> None:
    with _connect(database_path) as connection:
        connection.execute(
            "UPDATE feedback SET memory_synced = 1 WHERE id = ?", (feedback_id,)
        )
