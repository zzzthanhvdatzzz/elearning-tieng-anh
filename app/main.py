"""Điểm vào ứng dụng — cấu hình app, middleware, và các trang khung.

Sprint 0 (tuần 2, mốc M2): đăng nhập chạy được, tạo lớp chạy được.
Mỗi nhóm chức năng mới sẽ là một router riêng trong app/routers/.
"""
import os
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.csrf import CsrfCookieMiddleware, verify_csrf
from app.deps import current_user, optional_user
from app.models import User
from app.routers import (admin, api, auth, learning, parent, placement, practice, report,
                         speaking, teacher, writing)
from app.templating import templates

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="Hệ thống học tiếng Anh trực tuyến — Nhóm 05",
    dependencies=[Depends(verify_csrf)],  # CSRF áp cho MỌI endpoint ghi
)
app.add_middleware(CsrfCookieMiddleware)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
app.include_router(auth.router)
app.include_router(placement.router)
app.include_router(learning.router)
app.include_router(practice.router)
app.include_router(writing.router)
app.include_router(teacher.router)
app.include_router(report.router)
app.include_router(parent.router)
app.include_router(admin.router)
app.include_router(speaking.router)
app.include_router(api.router)
from app.routers import api_teacher  # noqa: E402  (import sau api để dùng lại api_user)

app.include_router(api_teacher.router)
from app.routers import api_class_revision  # noqa: E402

app.include_router(api_class_revision.router)
from app.routers import api_classwork  # noqa: E402

app.include_router(api_classwork.router)
from app.routers import api_classwork_audio  # noqa: E402

app.include_router(api_classwork_audio.router)
from app.routers import api_misc  # noqa: E402

app.include_router(api_misc.router)
from app.routers import api_parent_invitations  # noqa: E402

app.include_router(api_parent_invitations.router)
from app.routers import api_dashboard  # noqa: E402

app.include_router(api_dashboard.router)
from app.routers import api_notify  # noqa: E402

app.include_router(api_notify.router)
from app.routers import api_account  # noqa: E402

app.include_router(api_account.router)
from app.routers import api_video  # noqa: E402

app.include_router(api_video.router)
from app.routers import api_placement  # noqa: E402

app.include_router(api_placement.router)
from app.routers import api_admin_content  # noqa: E402

app.include_router(api_admin_content.router)

# Frontend Next.js chạy cổng 3000 → cần CORS kèm credentials (cookie phiên).
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

frontend_origin = os.getenv("FRONTEND_ORIGIN", "").strip().rstrip("/")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[frontend_origin] if frontend_origin else ["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Requested-With", "X-CSRF-Token"],
)


@app.on_event("startup")
def _start_background_jobs() -> None:
    """Worker báo cáo tuần chạy trong cùng tiến trình (mục 3.1) — tắt được bằng DISABLE_JOBS=1."""
    if os.getenv("DISABLE_JOBS") == "1" or os.getenv("VERCEL"):
        return
    from app.jobs import weekly_email

    weekly_email.start()


@app.get("/health")
def health():
    with db_engine().connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "db": "ok"}


@app.get("/api/jobs/hourly")
def scheduled_jobs(request: Request):
    secret = os.getenv("CRON_SECRET")
    if not secret or not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), f"Bearer {secret}".encode(),
    ):
        raise HTTPException(401, "Unauthorized")

    from app.jobs import weekly_email
    from app.services import object_storage

    with db_engine().begin() as connection:
        if connection.dialect.name == "postgresql" and not connection.scalar(
            text("SELECT pg_try_advisory_xact_lock(54027701)")
        ):
            return {"busy": True}
        reminders = weekly_email.remind_deadlines()
        weekly = weekly_email.run_weekly()
        if object_storage.enabled():
            object_storage.cleanup_abandoned()
    return {"reminders": reminders, "weekly_created": weekly["created"],
            "email_failures": len(weekly["failed"])}


def db_engine():
    from app.db import engine

    return engine


@app.get("/", response_class=HTMLResponse)
def index(request: Request, user: User | None = Depends(optional_user)):
    return templates.TemplateResponse(request, "index.html", {"user": user, "title": "Trang chủ"})


@app.get("/me", response_class=HTMLResponse)
def me(request: Request, user: User = Depends(current_user)):
    """Trang tạm: chứng minh phiên đăng nhập hoạt động và phân quyền đúng vai trò."""
    return templates.TemplateResponse(request, "me.html", {"user": user, "title": "Tài khoản"})

