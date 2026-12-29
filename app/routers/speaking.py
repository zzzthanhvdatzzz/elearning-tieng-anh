"""routers/speaking.py — S7 ghi âm / tải file bài nói (F7).

Hai đường vào: ghi âm bằng MediaRecorder (chỉ chạy HTTPS) hoặc tải file ghi âm sẵn
(phương án dự phòng cho rủi ro R2).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.deps import current_user, role_required
from app.models import Assignment, Class, Submission, User
from app.services import speaking as svc
from app.services import object_storage
from app.services.security import has_role
from app.services.storage import ALLOWED_EXT, MAX_AUDIO_BYTES, audio_response_path
from app.templating import templates

router = APIRouter(tags=["speaking"])


@router.get("/speaking/{lesson_id}", response_class=HTMLResponse)
def speaking_form(lesson_id: int, request: Request,
                  user: User = Depends(role_required("student")),
                  db: OrmSession = Depends(get_db), assignment_id: int | None = None):
    state = svc.speaking_state(db, user, lesson_id, assignment_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài nói")
    if state["attempts_left"] <= 0 and state["last"] is not None:
        suffix = f"?assignment_id={assignment_id}" if assignment_id is not None else ""
        return RedirectResponse(f"/speaking/{lesson_id}/result{suffix}", status_code=303)
    return templates.TemplateResponse(
        request, "speaking_form.html",
        {"user": user, "title": "Luyện nói", "max_mb": MAX_AUDIO_BYTES // (1024 * 1024),
         "exts": ", ".join(sorted(ALLOWED_EXT)), **state},
    )


@router.post("/speaking/{lesson_id}/upload")
def speaking_upload(lesson_id: int, request: Request,
                    file: UploadFile | None = File(None),
                    user: User = Depends(role_required("student")),
                    db: OrmSession = Depends(get_db), assignment_id: int | None = None):
    if file is None:
        return _error_page(request, db, user, lesson_id, "Chưa chọn file ghi âm", 422, assignment_id)

    data = file.file.read(MAX_AUDIO_BYTES + 1)
    submission, error = svc.submit_speaking(
        db, user, lesson_id, file.filename or "bai-noi.webm", data, assignment_id=assignment_id,
    )
    if error:
        return _error_page(request, db, user, lesson_id, error, 422, assignment_id)
    suffix = f"?assignment_id={assignment_id}" if assignment_id is not None else ""
    return RedirectResponse(f"/speaking/{lesson_id}/result{suffix}", status_code=303)


def _error_page(request, db, user, lesson_id, message, code, assignment_id=None):
    state = svc.speaking_state(db, user, lesson_id, assignment_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài nói")
    return templates.TemplateResponse(
        request, "speaking_form.html",
        {"user": user, "error": message, "max_mb": MAX_AUDIO_BYTES // (1024 * 1024),
         "exts": ", ".join(sorted(ALLOWED_EXT)), **state},
        status_code=code,
    )


@router.get("/speaking/{lesson_id}/result", response_class=HTMLResponse)
def speaking_result(lesson_id: int, request: Request,
                    user: User = Depends(role_required("student")),
                    db: OrmSession = Depends(get_db), assignment_id: int | None = None):
    state = svc.speaking_state(db, user, lesson_id, assignment_id, allow_withdrawn=True)
    if state is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài nói")
    return templates.TemplateResponse(
        request, "speaking_result.html",
        {"user": user, "title": "Bài nói của tôi", **state},
    )


@router.get("/audio/{submission_id}")
def audio(submission_id: int, user: User = Depends(current_user),
          db: OrmSession = Depends(get_db)):
    """Trả file audio có kiểm quyền — KHÔNG mount thư mục uploads tĩnh (NFR3, mục 1.3)."""
    submission = db.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi")

    # Mục 1.3: kiểm tra quyền TRƯỚC kiểm tra audio_path để người không có quyền luôn nhận 403.
    allowed = user.id == submission.student_id
    if not allowed and has_role(user, "teacher"):
        from app.services.ownership import owns_submission
        allowed = owns_submission(db, user, submission, ("speaking",))
    if not allowed:
        raise HTTPException(status_code=403, detail="Bạn không có quyền nghe bản ghi này")

    if not submission.audio_path:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi")

    if object_storage.remote(submission.audio_path):
        return object_storage.redirect(submission.audio_path)
    path = audio_response_path(submission.audio_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File đã bị xoá theo chính sách lưu trữ")
    return FileResponse(path)


@router.get("/teacher/speaking", response_class=HTMLResponse)
def teacher_speaking_queue(request: Request, user: User=Depends(role_required("teacher")),
                           db: OrmSession=Depends(get_db)):
    from app.services import speaking_queue
    return templates.TemplateResponse(request,"teacher_speaking_queue.html",
        {"user":user,"items":speaking_queue.queue(db,user)})


@router.get("/teacher/speaking/{submission_id}",response_class=HTMLResponse)
def teacher_speaking_open(request: Request, submission_id:int, user:User=Depends(role_required("teacher")),
                          db:OrmSession=Depends(get_db)):
    from app.services import speaking_queue, grading
    row=speaking_queue.detail(db,user,submission_id)
    if row is None: raise HTTPException(404,"Không tìm thấy bài nói")
    return templates.TemplateResponse(request,"teacher_speaking_grade.html",
        {"user":user,"item":row,"labels":grading.SPEAKING_LABELS})


@router.post("/teacher/speaking/{submission_id}/grade")
def teacher_speaking_grade(request:Request,submission_id:int,task:float=Form(...),
    pronunciation:float=Form(...),fluency:float=Form(...),vocab:float=Form(...),comment:str=Form(""),
    user:User=Depends(role_required("teacher")),db:OrmSession=Depends(get_db)):
    from app.services import grading,speaking_queue
    row=speaking_queue.detail(db,user,submission_id)
    if row is None: raise HTTPException(404,"Không tìm thấy bài nói")
    rubric=dict(task=task,pronunciation=pronunciation,fluency=fluency,vocab=vocab)
    sub,error=grading.grade_speaking(db,db.get(Submission,submission_id),rubric,user,comment)
    if error:
        return templates.TemplateResponse(request,"teacher_speaking_grade.html",
          {"user":user,"item":row,"labels":grading.SPEAKING_LABELS,"error":error},status_code=422)
    return RedirectResponse("/teacher/speaking",status_code=303)
