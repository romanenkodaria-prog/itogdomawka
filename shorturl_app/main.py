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


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS urls (
            short_id TEXT PRIMARY KEY,
            full_url TEXT NOT NULL,
            created_at TEXT NOT NULL,
            clicks INTEGER NOT NULL DEFAULT 0
        );
    """)
    conn.commit()
    conn.close()


@app.on_event("startup")
def startup():
    init_db()


def generate_short_id(length=6):
    chars = string.ascii_letters + string.digits
    return "".join(secrets.choice(chars) for _ in range(length))


@app.post("/shorten")
def shorten(data: URLIn):
    conn = get_conn()
    cur = conn.cursor()

    short_id = generate_short_id()
    created_at = datetime.utcnow().isoformat()

    cur.execute(
        "INSERT INTO urls (short_id, full_url, created_at, clicks) VALUES (?, ?, ?, 0);",
        (short_id, str(data.url), created_at)
    )

    conn.commit()
    conn.close()

    return {"short_id": short_id, "short_url": f"/{short_id}"}


@app.get("/stats/{short_id}")
def stats(short_id: str):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("SELECT short_id, full_url, created_at, clicks FROM urls WHERE short_id = ?;", (short_id,))
    row = cur.fetchone()
    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="Not found")

    return dict(row)


# ВАЖНО: этот эндпоинт должен быть последним, чтобы не мешать /stats/...
@app.get("/{short_id}")
def redirect(short_id: str):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("SELECT full_url FROM urls WHERE short_id = ?;", (short_id,))
    row = cur.fetchone()

    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Not found")

    cur.execute("UPDATE urls SET clicks = clicks + 1 WHERE short_id = ?;", (short_id,))
    conn.commit()
    conn.close()

    return RedirectResponse(row["full_url"], status_code=307)
