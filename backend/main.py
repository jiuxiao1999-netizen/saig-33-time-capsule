import json
import os
import re
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints, ValidationError

from . import config, db, llm_client, poster
from .nfc import encode_ndef
from .qr_svg import qr_svg
from .redline import Rejection, authorize, check_consent, check_creation, is_public, pass_hash, token_hash


@asynccontextmanager
async def lifespan(app):
    db.initialize()
    yield


api = APIRouter(prefix="/api/v1")
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)]


class Start(BaseModel):
    nickname: str = Field(default="", max_length=64)


class Turn(BaseModel):
    content: Text


class Draft(BaseModel):
    style: Literal["faithful", "letter", "note"] = "faithful"
    recipient_years: Literal[10] = 10


class Seal(BaseModel):
    session_id: str | None = Field(default=None, max_length=80)
    user_confirmed: bool
    title: Text
    author_name: Text
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    original_quotes: list[Text] = Field(default_factory=list, max_length=32)
    mood_theme: str = "sunset"
    custom_image_base64: str | None = None
    passcode: str = Field(min_length=4, max_length=32)
    unlock_years: Literal[10] = 10
    visibility: Literal["private"] = "private"


class Unlock(BaseModel):
    passcode: str | None = None
    access_token: str | None = None


class Log(BaseModel):
    mode: Literal["web_nfc", "ndef_download", "qr_copy", "simulated_tap"]


def get_capsule(conn, cid):
    row = conn.execute("SELECT * FROM capsules WHERE capsule_id=?", (cid,)).fetchone()
    if not row:
        raise Rejection(404, "NOT_FOUND", "未找到该胶囊")
    return row


def session(sid):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE session_id=?", (sid,)).fetchone()
    if not row:
        raise Rejection(404, "SESSION_NOT_FOUND", "未找到会话")
    messages = json.loads(row["messages_json"])
    return row, messages, [m["content"] for m in messages if m["role"] == "user"]


def save_session(row, messages, draft=None):
    with db.connect() as conn:
        changed = conn.execute("""UPDATE sessions SET revision=revision+1,messages_json=?,draft_json=?
            WHERE session_id=? AND revision=?""", (db.dump(messages), db.dump(draft) if draft else None,
                                                    row["session_id"], row["revision"]))
        if changed.rowcount != 1:
            raise Rejection(409, "SESSION_CHANGED", "会话已更新，请重新整理")


def elapsed(row):
    delta = datetime.now(timezone.utc) - datetime.fromisoformat(row["started_at"])
    return max(0, int(delta.total_seconds()))


@api.get("/health")
def health():
    with db.connect() as conn:
        count = conn.execute("SELECT count(*) FROM capsules WHERE " + db.PUBLIC).fetchone()[0]
    return dict(status="ok", version="1.0.1", llm_configured=llm_client.configured(),
                llm_model=llm_client.model(), llm_display_name="DeepSeek-V4.1-Flash-1214",
                db_ready=True, capsule_count_public=count)


@api.post("/sessions")
def start(body: Start = Start()):
    sid, stamp = secrets.token_urlsafe(24), db.now()
    reply = llm_client.chat([])
    messages = [dict(role="assistant", content=reply["assistant_message"])]
    with db.connect() as conn:
        conn.execute("INSERT INTO sessions(session_id,nickname,started_at,messages_json) VALUES(?,?,?,?)",
                     (sid, body.nickname.strip() or "此刻的我", stamp, db.dump(messages)))
    return dict(reply, session_id=sid, started_at=stamp, target_seconds=180, stage=1, total_stages=4)


@api.post("/sessions/{session_id}/message")
def message(session_id: str, body: Turn):
    row, messages, turns = session(session_id)
    if len(turns) >= 12:
        raise Rejection(400, "TURNS_COMPLETE", "聊到这里，已经有十二段心里话了。可以先整理成信，再慢慢补写。")
    messages.append(dict(role="user", content=body.content))
    reply = llm_client.chat(messages)
    messages.append(dict(role="assistant", content=reply["assistant_message"]))
    save_session(row, messages)
    n = len(turns) + 1
    return dict(reply, session_id=session_id, stage=min(4, n + 1), total_stages=4, elapsed_seconds=elapsed(row),
                can_draft=n >= 2, ready_to_draft=n >= 4, user_turn_count=n)


@api.post("/sessions/{session_id}/draft")
def draft(session_id: str, body: Draft = Draft()):
    row, messages, turns = session(session_id)
    if len(turns) < 2:
        raise Rejection(400, "MORE_TURNS_REQUIRED", "再聊一轮就可以整理了")
    result = llm_client.draft(messages, body.style)
    save_session(row, messages, result)
    return dict(result, session_id=session_id, elapsed_seconds=elapsed(row))


def landing(request, cid, unlock_date):
    base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if not base:
        scheme = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
        host = request.headers.get("host", "")
        if scheme not in ("http", "https") or not re.fullmatch(r"[A-Za-z0-9._:\[\]-]+", host):
            raise Rejection(400, "INVALID_HOST", "服务地址无效")
        base = scheme + "://" + host
    url = f"{base}/capsule.html?id={cid}"
    try:
        return url, encode_ndef(url, cid, unlock_date)
    except ValueError as exc:
        raise Rejection(400, "NDEF_TOO_LONG", str(exc)) from None


def links(request, cid, unlock_date, token):
    url, payload = landing(request, cid, unlock_date)
    path = f"/api/v1/capsules/{cid}"
    result = dict(nfc_url_passcode_only=url, ndef_download_url=path + "/ndef", poster_url=path + "/poster.png",
                  qr_svg=qr_svg(url), ndef_hex_preview=payload.hex(), ndef_byte_length=len(payload))
    if token:
        result["nfc_url_private"] = f"{url}#k={token}"
    return result


def anniversary(stamp):
    today = date.fromisoformat(stamp[:10])
    try:
        return today.replace(year=today.year + 10).isoformat()
    except ValueError:
        return today.replace(year=today.year + 10, day=28).isoformat()


@api.post("/capsules", status_code=201)
def create(request: Request, body: dict):
    check_creation(body.get("user_confirmed"), body.get("visibility", "private"))
    try:
        item = Seal.model_validate(body)
    except ValidationError:
        raise Rejection(400, "INVALID_CAPSULE", "请检查胶囊内容，并设置 4–32 位口令") from None
    if item.mood_theme not in config.THEMES or len(item.passcode.strip()) < 4:
        raise Rejection(400, "INVALID_CAPSULE", "请检查主题和口令")
    if item.session_id is not None:
        session(item.session_id)
    cid, token, salt = "mk_" + secrets.token_urlsafe(12), secrets.token_urlsafe(32), secrets.token_hex(16)
    stamp = db.now()
    unlock_date = anniversary(stamp)
    media = links(request, cid, unlock_date, token)
    photo = poster.custom_image(item.custom_image_base64)
    png = poster.render(cid, item.title, item.content, item.mood_theme, photo)
    path = f"posters/{cid}.png"
    digest = pass_hash(item.passcode, salt)
    with db.connect() as conn:
        try:
            conn.execute("""INSERT INTO capsules
                (capsule_id, session_id, title, author_name, content, original_quotes_json, mood_theme,
                 poster_path, created_at, unlock_date, passcode_salt, passcode_hash, token_hash)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (cid, item.session_id, item.title, item.author_name, item.content, db.dump(item.original_quotes),
                 item.mood_theme, path, stamp, unlock_date, salt, digest, token_hash(token)))
        except sqlite3.IntegrityError:
            raise Rejection(409, "ALREADY_SEALED", "该会话已经封存") from None
        db.audit(conn, cid, "sealed_private")
        with (config.data_dir() / path).open("xb") as out:
            out.write(png)
    return dict(media, capsule_id=cid, access_token=token, title=item.title, author_name=item.author_name,
                visibility="private", created_at=stamp, unlock_date=unlock_date)


def summary(row):
    cid = row["capsule_id"]
    return dict(capsule_id=cid, title=row["title"], author_name=row["author_name"],
                mood_theme=row["mood_theme"], visibility=row["visibility"], is_demo=bool(row["is_demo"]),
                demo_badge="系统虚拟示范 · 已获展示授权" if row["is_demo"] else None,
                created_at=row["created_at"], unlock_date=row["unlock_date"],
                public_consent_at=row["public_consent_at"], poster_url=f"/api/v1/capsules/{cid}/poster.png")


def detail(request, conn, row, token):
    cid = row["capsule_id"]
    trail = [dict(entry) for entry in conn.execute(
        "SELECT action,created_at FROM consent_audit_logs WHERE capsule_id=? ORDER BY id", (cid,)
    )] if token else []
    return dict(summary(row), content=row["content"], original_quotes=json.loads(row["original_quotes_json"]),
                audit_trail=trail, **links(request, cid, row["unlock_date"], token))


@api.get("/capsules/{capsule_id}/meta")
def meta(capsule_id: str):
    with db.connect() as conn:
        row = get_capsule(conn, capsule_id)
        return dict(capsule_id=capsule_id, exists=True, visibility=row["visibility"], is_demo=bool(row["is_demo"]),
                    unlock_date=row["unlock_date"], created_date=row["created_at"][:10], mood_theme=row["mood_theme"],
                    requires_auth=not is_public(row))


@api.post("/capsules/{capsule_id}/unlock")
def unlock(request: Request, capsule_id: str, body: Unlock = Unlock()):
    with db.connect() as conn:
        row = get_capsule(conn, capsule_id)
        token = authorize(conn, row, request, owner_only=True, body=body, issue=True)
        return dict(unlocked=True, access_token=token, capsule=detail(request, conn, row, token))


@api.get("/capsules/{capsule_id}")
def read(request: Request, capsule_id: str):
    with db.connect() as conn:
        row = get_capsule(conn, capsule_id)
        token = authorize(conn, row, request, issue=True)
        return detail(request, conn, row, token)


@api.get("/capsules/{capsule_id}/poster.png")
def picture(request: Request, capsule_id: str):
    with db.connect() as conn:
        row = get_capsule(conn, capsule_id)
        authorize(conn, row, request, query=True)
        return FileResponse(config.data_dir() / row["poster_path"], media_type="image/png")


@api.get("/capsules/{capsule_id}/ndef")
def ndef(request: Request, capsule_id: str):
    with db.connect() as conn:
        row = get_capsule(conn, capsule_id)
        authorize(conn, row, request, query=True)
        _, payload = landing(request, capsule_id, row["unlock_date"])
        return Response(payload, media_type="application/vnd.nfc.ndef",
                        headers={"Content-Disposition": f'attachment; filename="{capsule_id}.ndef"'})


@api.post("/capsules/{capsule_id}/nfc-log")
def log(request: Request, capsule_id: str, body: Log):
    with db.connect() as conn:
        authorize(conn, get_capsule(conn, capsule_id), request, owner_only=True)
        conn.execute("INSERT INTO nfc_write_logs(capsule_id,mode,created_at) VALUES(?,?,?)",
                     (capsule_id, body.mode, db.now()))
    return dict(logged=True, mode=body.mode)


@api.post("/capsules/{capsule_id}/visibility")
def visibility(request: Request, capsule_id: str, body: dict):
    with db.connect() as conn:
        authorize(conn, get_capsule(conn, capsule_id), request, owner_only=True)
        state = body.get("visibility")
        statement = stamp = None
        if state == "public":
            statement = body.get("consent_statement")
            check_consent(body.get("consent_acknowledged"), statement)
            stamp = db.now()
        elif state != "private":
            raise Rejection(400, "INVALID_VISIBILITY", "请选择私密或公开")
        conn.execute("UPDATE capsules SET visibility=?,public_consent=?,public_consent_at=? WHERE capsule_id=?",
                     (state, int(state == "public"), stamp, capsule_id))
        db.audit(conn, capsule_id, "made_public" if stamp else "revoked", statement)
        count = conn.execute("SELECT COUNT(*) FROM consent_audit_logs WHERE capsule_id=?", (capsule_id,)).fetchone()[0]
    return dict(capsule_id=capsule_id, visibility=state, public_consent_at=stamp, audit_count=count)


@api.get("/public/capsules")
def wall():
    with db.connect() as conn:
        return [summary(row) for row in conn.execute(
            "SELECT * FROM capsules WHERE " + db.PUBLIC + " ORDER BY created_at DESC")]


def create_app():
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(api)

    @app.exception_handler(Rejection)
    async def rejected(request, exc):
        return JSONResponse(dict(code=exc.code, detail=exc.detail), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse(dict(code="INVALID_INPUT", detail="请检查输入内容"), status_code=400)

    @app.middleware("http")
    async def privacy(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "private, no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    frontend = config.frontend_dir()
    if frontend.is_dir():
        @app.get("/")
        def index():
            return FileResponse(frontend / "index.html")

        @app.get("/{page}.html")
        def html(page: Literal["index", "capsule", "gallery", "mine"]):
            return FileResponse(frontend / f"{page}.html")

        for directory in ("css", "js"):
            if (frontend / directory).is_dir():
                app.mount("/" + directory, StaticFiles(directory=frontend / directory))
    return app


if __name__ == "__main__":
    import uvicorn
    config.load_env()
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.getenv("PORT", "8734")), access_log=False)
else:
    app = create_app()
