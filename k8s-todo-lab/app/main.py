from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import os
import psycopg2
import psycopg2.extras

app = FastAPI(title="Todo API", version="1.0.0")

# ── Config depuis variables d'env (ConfigMap / Secret K8s) ──────────────────
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "tododb")
DB_USER = os.getenv("DB_USER", "todo")
DB_PASS = os.getenv("DB_PASSWORD", "secret")
APP_ENV = os.getenv("APP_ENV", "development")


def get_conn():
    return psycopg2.connect(
        host=DB_HOST, port=DB_PORT,
        dbname=DB_NAME, user=DB_USER, password=DB_PASS
    )


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS todos (
            id SERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            done BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT NOW()
        )
    """)
    conn.commit()
    cur.close()
    conn.close()


@app.on_event("startup")
def startup():
    try:
        init_db()
    except Exception as e:
        print(f"[WARN] DB init failed (normal si Postgres pas encore prêt): {e}")


# ── Modèles ──────────────────────────────────────────────────────────────────
class TodoCreate(BaseModel):
    title: str

class TodoUpdate(BaseModel):
    title: Optional[str] = None
    done: Optional[bool] = None

class Todo(BaseModel):
    id: int
    title: str
    done: bool


# ── Routes ───────────────────────────────────────────────────────────────────
@app.get("/healthz")
def health():
    """Liveness probe K8s"""
    return {"status": "ok", "env": APP_ENV}


@app.get("/readyz")
def ready():
    """Readiness probe K8s — vérifie que la DB est joignable"""
    try:
        conn = get_conn()
        conn.close()
        return {"status": "ready"}
    except Exception:
        raise HTTPException(status_code=503, detail="DB not reachable")


@app.get("/todos", response_model=List[Todo])
def list_todos():
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT id, title, done FROM todos ORDER BY id")
    rows = cur.fetchall()
    cur.close(); conn.close()
    return rows


@app.post("/todos", response_model=Todo, status_code=201)
def create_todo(todo: TodoCreate):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute(
        "INSERT INTO todos (title) VALUES (%s) RETURNING id, title, done",
        (todo.title,)
    )
    row = cur.fetchone()
    conn.commit(); cur.close(); conn.close()
    return row


@app.patch("/todos/{todo_id}", response_model=Todo)
def update_todo(todo_id: int, update: TodoUpdate):
    conn = get_conn()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT id, title, done FROM todos WHERE id = %s", (todo_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Todo not found")
    new_title = update.title if update.title is not None else row["title"]
    new_done  = update.done  if update.done  is not None else row["done"]
    cur.execute(
        "UPDATE todos SET title=%s, done=%s WHERE id=%s RETURNING id, title, done",
        (new_title, new_done, todo_id)
    )
    row = cur.fetchone()
    conn.commit(); cur.close(); conn.close()
    return row


@app.delete("/todos/{todo_id}", status_code=204)
def delete_todo(todo_id: int):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM todos WHERE id = %s RETURNING id", (todo_id,))
    if not cur.fetchone():
        raise HTTPException(status_code=404, detail="Todo not found")
    conn.commit(); cur.close(); conn.close()
