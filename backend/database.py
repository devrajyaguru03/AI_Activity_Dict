import sqlite3
from contextlib import closing
import config as cfg


def query(sql: str, args: tuple = ()) -> list[dict]:
    with closing(sqlite3.connect(cfg.DB)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return [dict(row) for row in db.execute(sql, args)]


def init() -> None:
    cfg.DB.parent.mkdir(parents=True, exist_ok=True)
    cfg.IMAGES.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cfg.DB)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, company_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE, password TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))""")
        db.execute("""CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL, expires_at TEXT NOT NULL)""")
        host = db.execute(
            "SELECT company_name,password FROM users WHERE email=?", (cfg.HOST_EMAIL,)
        ).fetchone()
        if host is None:
            db.execute(
                "INSERT INTO users(company_name,email,password) VALUES(?,?,?)",
                (cfg.HOST_COMPANY_NAME, cfg.HOST_EMAIL, cfg.HOST_PASSWORD),
            )
        elif host != (cfg.HOST_COMPANY_NAME, cfg.HOST_PASSWORD):
            raise RuntimeError(
                "Reserved Host email conflicts with an existing account."
            )
        db.execute("""CREATE TABLE IF NOT EXISTS cameras (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id), name TEXT NOT NULL, location TEXT NOT NULL,
        source_type TEXT NOT NULL CHECK(source_type IN ('usb','ip')), source TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))""")
        db.execute("""CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
        camera_id INTEGER REFERENCES cameras(id) ON DELETE SET NULL,
        camera_name TEXT NOT NULL, camera_location TEXT NOT NULL, activity TEXT NOT NULL,
        confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1),
        snapshot_path TEXT NOT NULL UNIQUE, detected_at TEXT NOT NULL)""")

        for table in ("cameras", "alerts"):
            columns = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
            if "user_id" not in columns:
                if db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                    raise RuntimeError(
                        f"Choose an owner for existing {table} before migrating."
                    )
                db.execute(
                    f"ALTER TABLE {table} ADD COLUMN user_id INTEGER NOT NULL REFERENCES users(id)"
                )
        db.execute("CREATE INDEX IF NOT EXISTS cameras_owner ON cameras(user_id)")
        db.execute(
            "CREATE INDEX IF NOT EXISTS alerts_owner ON alerts(user_id,detected_at)"
        )
        db.execute("CREATE INDEX IF NOT EXISTS sessions_owner ON sessions(user_id)")


def user_by_email(email: str):
    rows = query("SELECT * FROM users WHERE email=?", (email,))
    return rows[0] if rows else None


def register(company: str, email: str, password: str):
    return query(
        """INSERT INTO users(company_name,email,password) VALUES(?,?,?)
        ON CONFLICT(email) DO NOTHING RETURNING id,company_name,email""",
        (company, email, password),
    )


def create_session(digest: str, owner: int, now: str, expires: str):
    query("DELETE FROM sessions WHERE expires_at<=?", (now,))
    query("INSERT INTO sessions VALUES(?,?,?,?)", (digest, owner, now, expires))


def session_user(digest: str, now: str):
    return query(
        """SELECT u.id,u.company_name,u.email FROM users u JOIN sessions s ON u.id=s.user_id
        WHERE s.token_hash=? AND s.expires_at>?""",
        (digest, now),
    )


def logout(digest: str):
    query("DELETE FROM sessions WHERE token_hash=?", (digest,))


def enabled_cameras():
    return query("SELECT * FROM cameras WHERE enabled=1")


def cameras(owner: int) -> list[dict]:
    return query("SELECT * FROM cameras WHERE user_id=? ORDER BY id", (owner,))


def sources():
    return query("SELECT id,user_id,source,source_type FROM cameras")


def get_camera(key: int, owner: int) -> dict | None:
    rows = query("SELECT * FROM cameras WHERE id=? AND user_id=?", (key, owner))
    return rows[0] if rows else None


def save(values: tuple, key: int | None, owner: int) -> None:
    if key is None:
        query(
            "INSERT INTO cameras(name,location,source_type,source,user_id) VALUES(?,?,?,?,?)",
            (*values, owner),
        )
    else:
        query(
            "UPDATE cameras SET name=?,location=?,source_type=?,source=? WHERE id=? AND user_id=?",
            (*values, key, owner),
        )


def enable(key: int, enabled: bool, owner: int) -> None:
    query(
        "UPDATE cameras SET enabled=? WHERE id=? AND user_id=?", (enabled, key, owner)
    )


def remove_camera(key: int, owner: int) -> None:
    query("DELETE FROM cameras WHERE id=? AND user_id=?", (key, owner))


def add_alert(
    camera: dict, activity: str, score: float, filename: str, timestamp: str
) -> None:
    query(
        """INSERT INTO alerts(user_id,camera_id,camera_name,camera_location,activity,confidence,snapshot_path,detected_at)
          VALUES(?,?,?,?,?,?,?,?)""",
        (
            camera["user_id"],
            camera["id"],
            camera["name"],
            camera["location"],
            activity,
            score,
            filename,
            timestamp,
        ),
    )


def alerts(limit: int, owner: int) -> list[dict]:
    return query(
        """SELECT id,camera_id,camera_name,camera_location,activity,confidence,detected_at
                    FROM alerts WHERE user_id=? ORDER BY detected_at DESC,id DESC LIMIT ?""",
        (owner, limit),
    )


def snapshot(key: int, owner: int) -> list[dict]:
    return query(
        "SELECT snapshot_path FROM alerts WHERE id=? AND user_id=?", (key, owner)
    )


def remove_alert(key: int, owner: int) -> None:
    query("DELETE FROM alerts WHERE id=? AND user_id=?", (key, owner))
