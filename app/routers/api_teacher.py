"""routers/api_teacher.py — JSON cho giáo viên: chấm bài viết/nói, hàng đợi, lớp học.

Tách khỏi api.py để file không dài quá 500 dòng (NFR5).
"""
from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import Assignment, Class, Lesson, Submission, User
from app.routers.api import api_user
from app.services import assignments as asg_svc
from app.services import classes as cls_svc
from app.services import grading as grading_svc
from app.services import speaking_queue as speaking_q
from app.services import writing as writing_svc
from app.services import object_storage
from app.services.security import get_session_user, has_role
from app.services.storage import audio_response_path

router = APIRouter(prefix="/api", tags=["api-teacher"])


def teacher_only(user: User = Depends(api_user)) -> User:
    if not has_role(user, "teacher"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho giáo viên")
    return user


def _owned(db: OrmSession, teacher: User, submission_id: int) -> Submission:
    submission = db.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài nộp")
    allowed = db.query(Assignment).join(Class, Class.id == Assignment.class_id).filter(
        Assignment.id == submission.assignment_id, Class.teacher_id == teacher.id
    ).first()
    if allowed is None:
        raise HTTPException(status_code=403, detail="Bài nộp không thuộc lớp bạn phụ trách")
    return submission


@router.get("/teacher/parent-requests")
def parent_requests(user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    from app.services import parent as parent_svc

    return {"items": [
        {"id": r["link"].id, "student": r["student"].full_name or r["student"].email,
         "student_id": r["student"].id,
         "klass": r["klass"].name,
         "parent": (r["parent"].full_name or r["parent"].email) if r["parent"] else "",
         "parent_email": r["parent"].email if r["parent"] else "",
         "at": r["link"].requested_at.strftime("%d/%m/%Y %H:%M") if r["link"].requested_at else ""}
        for r in parent_svc.pending_for_teacher(db, user)
    ]}


@router.post("/teacher/parent-requests/{link_id}")
def decide_parent(link_id: int, payload: dict = Body(...),
                  user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    from app.services import parent as parent_svc

    ok, error = parent_svc.decide(db, user, link_id, bool(payload.get("approve")))
    if not ok:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True}


@router.post("/teacher/classes")
def create_class(payload: dict = Body(...), user: User = Depends(teacher_only),
                 db: OrmSession = Depends(get_db)):
    name = str(payload.get("name", "")).strip()
    try:
        grade = int(payload.get("grade", 8))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Khối lớp không hợp lệ")
    if not name:
        raise HTTPException(status_code=422, detail="Cần đặt tên lớp")
    if grade not in (8, 10):
        raise HTTPException(status_code=422, detail="Bản MVP chỉ hỗ trợ khối 8 và khối 10")
    klass = cls_svc.create_class(db, user, name, grade)
    return {"ok": True, "id": klass.id, "join_code": klass.join_code}


@router.get("/teacher/classes/{class_id}")
def class_detail(class_id: int, user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = cls_svc.owned_class(db, user, class_id)
    if klass is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lớp")
    assignments = db.execute(
        select(Assignment).where(Assignment.class_id == klass.id)
        .order_by(Assignment.created_at.desc())
    ).scalars().all()
    return {
        "klass": {"id": klass.id, "name": klass.name, "grade": klass.grade,
                  "join_code": klass.join_code},
        "roster": [{"id": r["student"].id, "name": r["student"].full_name or r["student"].email,
                    "email": r["student"].email, "cefr": r["student"].cefr_level}
                   for r in cls_svc.roster(db, klass)],
        "lessons": [{"id": l.id, "code": l.code, "title": l.title}
                    for l in asg_svc.lessons_for_class(db, klass)],
        "assignments": [{"id": a.id, "title": a.title, "kind": a.kind,
                         "lesson_id": a.lesson_id,
                         "deadline": asg_svc.deadline_iso(a.deadline),
                         "max_attempts": a.max_attempts} for a in assignments],
    }


@router.post("/teacher/classes/{class_id}/students")
def add_student(class_id: int, payload: dict = Body(...),
                user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = cls_svc.owned_class(db, user, class_id)
    if klass is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lớp")
    _, error = cls_svc.add_student_by_email(db, klass, str(payload.get("email", "")))
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True}


@router.delete("/teacher/classes/{class_id}/students/{student_id}")
def remove_student(class_id: int, student_id: int, user: User = Depends(teacher_only),
                   db: OrmSession = Depends(get_db)):
    klass = cls_svc.owned_class(db, user, class_id)
    if klass is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lớp")
    cls_svc.remove_student(db, klass, student_id)
    return {"ok": True}


class AssignmentCreate(BaseModel):
    title: str = ""
    lesson_id: int | None = None
    deadline: str | None = None
    max_attempts: int = 1
    kind: str = "practice"


@router.post("/teacher/classes/{class_id}/assignments")
def create_assignment(class_id: int, payload: AssignmentCreate,
                      user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = cls_svc.owned_class(db, user, class_id)
    if klass is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lớp")
    lesson = db.get(Lesson, payload.lesson_id) if payload.lesson_id else None
    deadline = asg_svc.parse_deadline(payload.deadline)
    if payload.deadline and deadline is None:
        raise HTTPException(status_code=422, detail="Hạn nộp không đúng định dạng")
    assignment, error = asg_svc.create_assignment(
        db, user, klass, lesson, payload.title, deadline, payload.max_attempts, payload.kind)
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True, "id": assignment.id}


class AssignmentLesson(BaseModel):
    lesson_id: int


@router.put("/teacher/classes/{class_id}/assignments/{assignment_id}/lesson")
def attach_lesson(class_id: int, assignment_id: int, payload: AssignmentLesson,
                  user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = cls_svc.owned_class(db, user, class_id)
    assignment = db.get(Assignment, assignment_id)
    if klass is None or assignment is None or assignment.class_id != class_id:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài giao.")
    if assignment.lesson_id is not None:
        raise HTTPException(status_code=409, detail="Bài giao đã có bài học.")
    lesson = db.get(Lesson, payload.lesson_id)
    if error := asg_svc.validate_assignment_lesson(klass, lesson, assignment.kind):
        raise HTTPException(status_code=422, detail=error)
    attached = db.execute(update(Assignment).where(
        Assignment.id == assignment.id, Assignment.lesson_id.is_(None),
    ).values(lesson_id=lesson.id).returning(Assignment.id)).scalar_one_or_none()
    if attached is None:
        raise HTTPException(status_code=409, detail="Bài giao đã có bài học.")
    asg_svc.attach_assignment_questions(db, assignment, lesson)
    db.commit()
    return {"ok": True}


@router.get("/teacher/classes/{class_id}/report.xlsx")
def class_report_xlsx(class_id: int, user: User = Depends(teacher_only),
                      db: OrmSession = Depends(get_db)):
    """Xuất bảng điểm lớp ra Excel — để in/gửi phụ huynh hoặc nộp kèm báo cáo."""
    import io

    from fastapi.responses import StreamingResponse
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    from app.services import report as report_svc

    klass = cls_svc.owned_class(db, user, class_id)
    if klass is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lớp")
    r = report_svc.class_report(db, klass)

    wb = Workbook()
    ws = wb.active
    ws.title = "Bang diem"
    head = ["Học sinh", "Email", "CEFR", "Số bài đã nộp", "Điểm trung bình", "Phút học", "Cần hỗ trợ"]
    ws.append(head)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="35664B")
        cell.alignment = Alignment(horizontal="center")

    for row in r["rows"]:
        student = row["student"]
        ws.append([
            student.full_name or student.email, student.email, student.cefr_level or "",
            row["attempts"], row["avg"], row["minutes"], "Có" if row["needs_help"] else "",
        ])
    widths = [28, 30, 8, 14, 16, 12, 12]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w
    ws.append([])
    ws.append(["Điểm trung bình lớp", "", "", "", r["class_avg"], "", ""])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    # Tên tệp có dấu tiếng Việt không được đặt thẳng vào header (latin-1) → dùng RFC 5987
    from urllib.parse import quote

    ascii_name = f"bang-diem-lop-{klass.id}.xlsx"
    pretty = f"bang-diem-{klass.name.replace(' ', '-')}.xlsx"
    return StreamingResponse(
        buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition":
                 f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(pretty)}"},
    )


@router.get("/teacher/classes/{class_id}/report")
def class_report(class_id: int, user: User = Depends(teacher_only),
                 db: OrmSession = Depends(get_db)):
    from app.services import report as report_svc

    klass = cls_svc.owned_class(db, user, class_id)
    if klass is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lớp")
    r = report_svc.class_report(db, klass)
    return {
        "klass": {"id": klass.id, "name": klass.name},
        "students": r["students"], "class_avg": r["class_avg"],
        "rows": [{"id": row["student"].id, "name": row["student"].full_name or row["student"].email,
                  "attempts": row["attempts"], "avg": row["avg"],
                  "minutes": row["minutes"], "needs_help": row["needs_help"]}
                 for row in r["rows"]],
    }


@router.get("/teacher/lessons")
def teacher_lessons(user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    """Toàn bộ bài học thuộc khối giáo viên dạy + trạng thái video. Trang gắn video dùng endpoint này."""
    from app.models import Lesson, Unit
    from app.services import video as video_svc

    grades = video_svc.grades_of_teacher(db, user)
    if not grades:
        return {"items": [], "grades": []}

    rows = db.execute(
        select(Lesson, Unit).join(Unit, Unit.id == Lesson.unit_id)
        .where(Unit.grade.in_(grades)).order_by(Unit.grade, Unit.order_no, Lesson.order_no)
    ).all()
    items = []
    for lesson, unit in rows:
        v = video_svc.info(lesson)
        items.append({
            "id": lesson.id, "code": lesson.code, "title": lesson.title,
            "skill": lesson.skill, "grade": unit.grade, "unit": unit.title,
            "video_kind": v["kind"], "video_title": v["title"],
        })
    return {"items": items, "grades": sorted(grades)}


@router.get("/teacher/classes")
def teacher_classes(user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    return {"items": [
        {"id": r["klass"].id, "name": r["klass"].name, "grade": r["klass"].grade,
         "join_code": r["klass"].join_code, "students": r["students"]}
        for r in cls_svc.teacher_classes(db, user)
    ]}


@router.get("/teacher/submissions")
def teacher_queue(kind: str = "writing", q: str = "", class_id: int | None = None,
                  user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    """Hàng đợi chấm. Lọc theo tên/email học sinh và theo lớp (q, class_id)."""
    rows = []
    if kind == "writing":
        queue = writing_svc.teacher_queue(db, user)
    else:
        queue = []
    needle = q.strip().lower()
    for s in queue:
        assignment = db.get(Assignment, s.assignment_id)
        student = db.get(User, s.student_id)
        if class_id is not None and (assignment is None or assignment.class_id != class_id):
            continue
        if needle and needle not in ((student.full_name or "") + " " + (student.email or "")).lower():
            continue
        rows.append({
            "id": s.id, "student": student.full_name or student.email if student else "",
            "title": assignment.title if assignment else "",
            "kind": assignment.kind if assignment else "",
            "words": writing_svc.word_count(s.text_content or ""),
            "has_audio": bool(s.audio_path),
            "submitted_at": s.submitted_at.isoformat(),
        })
    return {"items": rows}


@router.get("/teacher/submissions/{submission_id}")
def submission_detail(submission_id: int, user: User = Depends(teacher_only),
                      db: OrmSession = Depends(get_db)):
    sub = _owned(db, user, submission_id)
    assignment = db.get(Assignment, sub.assignment_id)
    student = db.get(User, sub.student_id)
    return {
        "id": sub.id, "kind": assignment.kind if assignment else "",
        "title": assignment.title if assignment else "",
        "student": (student.full_name or student.email) if student else "",
        "text": sub.text_content or "", "has_audio": bool(sub.audio_path),
        "words": writing_svc.word_count(sub.text_content or ""),
        "status": sub.status, "auto_score": sub.auto_score,
        "criteria": grading_svc.RUBRIC_CRITERIA, "labels": grading_svc.RUBRIC_LABELS,
    }


@router.post("/teacher/submissions/{submission_id}/grade")
def grade(submission_id: int, payload: dict = Body(...),
          user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    sub = _owned(db, user, submission_id)
    rubric = {c: float(payload[c]) for c in grading_svc.RUBRIC_CRITERIA if c in payload}
    graded, error = grading_svc.grade_writing(db, sub, rubric, user, str(payload.get("comment", "")))
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True, "final_score": graded.final_score, "teacher_score": graded.teacher_score}


# ------------------------------------------------------------------ chấm bài nói


@router.get("/teacher/speaking")
def speaking_queue(only_pending: bool = True, user: User = Depends(teacher_only),
                   db: OrmSession = Depends(get_db)):
    return {"items": speaking_q.queue(db, user, only_pending=only_pending),
            "labels": grading_svc.SPEAKING_LABELS}


@router.get("/teacher/speaking/{submission_id}")
def speaking_detail(submission_id: int, user: User = Depends(teacher_only),
                    db: OrmSession = Depends(get_db)):
    data = speaking_q.detail(db, user, submission_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài nói của lớp bạn")
    return {**data,
            "criteria": grading_svc.SPEAKING_CRITERIA,
            "labels": grading_svc.SPEAKING_LABELS,
            "rubric": grading_svc.rubric_of(db, submission_id),
            "feedback": grading_svc.feedback_of(db, submission_id)}


@router.post("/teacher/speaking/{submission_id}/grade")
def speaking_grade(submission_id: int, payload: dict = Body(...),
                   user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    sub = _owned(db, user, submission_id)
    # Chỉ lấy tiêu chí giáo viên thực sự gửi lên: thiếu tiêu chí phải bị từ chối,
    # KHÔNG tự điền 0 (nếu điền 0 thì bài bị trừ điểm mà không ai biết vì sao).
    rubric = {c: float(payload[c]) for c in grading_svc.SPEAKING_CRITERIA if c in payload}
    graded, error = grading_svc.grade_speaking(db, sub, rubric, user,
                                               str(payload.get("comment", "")))
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True, "final_score": graded.final_score, "teacher_score": graded.teacher_score}


@router.post("/teacher/submissions/{submission_id}/reopen")
def reopen_submission(submission_id: int, payload: dict = Body(...),
                      user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    sub = _owned(db, user, submission_id)
    ok, error = grading_svc.reopen(db, sub, user, str(payload.get("reason", "")))
    if not ok:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True}


@router.get("/submissions/{submission_id}/audio")
def submission_audio(submission_id: int, request: Request, db: OrmSession = Depends(get_db)):
    """Nghe lại bài nói. Quyền: chính chủ hoặc giáo viên lớp đó — quản trị KHÔNG được nghe."""
    user = get_session_user(db, request.cookies.get("sid"))
    if user is None:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")

    sub = db.get(Submission, submission_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="Không có file ghi âm")

    is_class_teacher = has_role(user, "teacher") and (
        db.query(Assignment).join(Class, Class.id == Assignment.class_id).filter(
            Assignment.id == sub.assignment_id, Class.teacher_id == user.id
        ).first() is not None
    )
    allowed = sub.student_id == user.id or is_class_teacher
    if not allowed:
        raise HTTPException(status_code=403, detail="Bạn không có quyền nghe bài này")

    if not sub.audio_path:
        raise HTTPException(status_code=404, detail="Không có file ghi âm")

    if object_storage.remote(sub.audio_path):
        return object_storage.redirect(sub.audio_path)
    path = audio_response_path(sub.audio_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="File ghi âm đã bị xoá theo quy định lưu trữ")
    return FileResponse(path, filename=path.name)


# ------------------------------------------------------------------ học sinh: bài viết


@router.get("/writing/{lesson_id}")
def writing_state(lesson_id: int, user: User = Depends(api_user), db: OrmSession = Depends(get_db),
                  assignment_id: int | None = None):
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    state = writing_svc.writing_state(db, user, lesson_id, assignment_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết")
    return {
        "lesson": {"id": state["lesson"].id, "title": state["lesson"].title},
        "assignment_id": state["assignment"].id, "student_id": user.id,
        "prompt": state["prompt"], "min_words": state["min_words"],
        "attempts_left": state["attempts_left"], "max_attempts": state["assignment"].max_attempts,
        "last": ({"id": state["last"].id, "text": state["last"].text_content,
                  "status": state["last"].status, "score": state["last"].final_score}
                 if state["last"] else None),
    }


@router.post("/writing/{lesson_id}/submit")
def writing_submit(lesson_id: int, payload: dict = Body(...),
                   user: User = Depends(api_user), db: OrmSession = Depends(get_db),
                   assignment_id: int | None = None):
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    sub, error = writing_svc.submit_writing(db, user, lesson_id, str(payload.get("text", "")), assignment_id)
    if error:
        raise HTTPException(status_code=422, detail=error)
    return {"ok": True, "submission_id": sub.id, "status": sub.status}


@router.get("/writing/{lesson_id}/result")
def writing_result(lesson_id: int, user: User = Depends(api_user), db: OrmSession = Depends(get_db),
                   assignment_id: int | None = None):
    if not has_role(user, "student"):
        raise HTTPException(status_code=403, detail="Chỉ dành cho học sinh")
    state = writing_svc.writing_state(db, user, lesson_id, assignment_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết")
    last = state["last"]
    if last is None:
        return {"submission": None}
    rubric = grading_svc.rubric_of(db, last.id) if last.status == "graded" else {}
    return {
        "submission": {"id": last.id, "text": last.text_content, "status": last.status,
                       "score": last.final_score, "attempt_no": last.attempt_no},
        "rubric": rubric, "feedback": grading_svc.feedback_of(db, last.id),
        "labels": grading_svc.RUBRIC_LABELS, "attempts_left": state["attempts_left"],
    }
