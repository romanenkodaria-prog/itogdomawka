import sqlite3
import string
import secrets
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl


DB_PATH = "/app/data/shorturl.db"

app = FastAPI(title="URL Shortener with SQLite")


class URLIn(BaseModel):
    url: HttpUrl


def get_conn() -> sqlite3.Connection:
    # check_same_thread=False удобно для FastAPI, т.к. запросы обрабатываются в разных потоках
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS urls (
            short_id   TEXT PRIMARY KEY,
            full_url   TEXT NOT NULL,
            created_at TEXT NOT NULL,
            clicks     INTEGER NOT NULL DEFAULT 0
        );
        """
    )
    conn.commit()
    conn.close()


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def generate_short_id(length: int = 6) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def create_unique_short_id(conn: sqlite3.Connection) -> str:
    cur = conn.cursor()
    for _ in range(20):
        short_id = generate_short_id(6)
        cur.execute("SELECT 1 FROM urls WHERE short_id = ?;", (short_id,))
        if cur.fetchone() is None:
            return short_id
    # На очень редкий случай коллизий
    raise HTTPException(status_code=500, detail="Could not generate unique short id")


@app.post("/shorten")
def shorten(payload: URLIn):
    conn = get_conn()
    cur = conn.cursor()

    short_id = create_unique_short_id(conn)
    created_at = datetime.utcnow().isoformat()

    cur.execute(
        "INSERT INTO urls (short_id, full_url, created_at, clicks) VALUES (?, ?, ?, 0);",
        (short_id, str(payload.url), created_at),
    )
    conn.commit()
    conn.close()

    # Возвращаем и short_id, и короткий URL (удобно для проверки)
    return {"short_id": short_id, "short_url": f"/{short_id}", "full_url": str(payload.url)}


@app.get("/{short_id}")
def redirect_to_url(short_id: str):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("SELECT full_url FROM urls WHERE short_id = ?;", (short_id,))
    row = cur.fetchone()
    if row is None:
        conn.close()
        raise HTTPException(status_code=404, detail="Short URL not found")

    # увеличиваем счётчик кликов
    cur.execute("UPDATE urls SET clicks = clicks + 1 WHERE short_id = ?;", (short_id,))
    conn.commit()
    conn.close()

    return RedirectResponse(url=row["full_url"], status_code=307)


@app.get("/stats/{short_id}")
def stats(short_id: str):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        "SELECT short_id, full_url, created_at, clicks FROM urls WHERE short_id = ?;",
        (short_id,),
    )
    row = cur.fetchone()
    conn.close()

    if row is None:
        raise HTTPException(status_code=404, detail="Short URL not found")

    return {
        "short_id": row["short_id"],
        "full_url": row["full_url"],
        "created_at": row["created_at"],
        "clicks": row["clicks"],
    }