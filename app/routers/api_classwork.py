"""routers/api_classwork.py — API quản lý từng bài giao, ngoại lệ cá nhân, giao bù, nhắc nộp và thu hồi."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import User
from app.routers.api_teacher import teacher_only
from app.services import assignments as asg_svc
from app.services import classes as cls_svc
from app.services import classwork as cw_svc

router = APIRouter(prefix="/api/teacher/classes", tags=["api-classwork"])


def _owned(db: OrmSession, teacher: User, class_id: int):
    klass = cls_svc.owned_class(db, teacher, class_id)
    if klass is None:
        raise HTTPException(404, "Không tìm thấy lớp.")
    return klass


@router.get("/{class_id}/assignments/{assignment_id}")
def get_assignment_detail(class_id: int, assignment_id: int,
                          user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = _owned(db, user, class_id)
    data = cw_svc.assignment_detail(db, klass, assignment_id)
    if data is None:
        raise HTTPException(404, "Không tìm thấy bài giao.")
    return data


class AddRecipientsPayload(BaseModel):
    student_ids: list[int] = Field(min_length=1, max_length=200)
    deadline: str | None = None
    max_attempts: int | None = None


@router.post("/{class_id}/assignments/{assignment_id}/recipients")
def add_recipients(class_id: int, assignment_id: int, payload: AddRecipientsPayload,
                   user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = _owned(db, user, class_id)
    deadline = asg_svc.parse_deadline(payload.deadline)
    if payload.deadline and deadline is None:
        raise HTTPException(422, "Hạn nộp không đúng định dạng.")
    added, err = cw_svc.add_recipients(
        db, user, klass, assignment_id, payload.student_ids, deadline, payload.max_attempts,
    )
    if err:
        raise HTTPException(422, err)
    return {"ok": True, "added": added}


class RecipientUpdatePayload(BaseModel):
    deadline: str | None = None
    clear_deadline: bool = False
    max_attempts: int | None = None
    clear_max_attempts: bool = False
    exempt: bool | None = None
    request_revision: bool = False
    reason: str = ""


@router.put("/{class_id}/assignments/{assignment_id}/recipients/{student_id}")
def update_recipient(class_id: int, assignment_id: int, student_id: int,
                     payload: RecipientUpdatePayload,
                     user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = _owned(db, user, class_id)
    deadline = asg_svc.parse_deadline(payload.deadline)
    if payload.deadline and deadline is None:
        raise HTTPException(422, "Hạn nộp không đúng định dạng.")
    ok, err = cw_svc.update_recipient(
        db, user, klass, assignment_id, student_id,
        deadline=deadline, clear_deadline=payload.clear_deadline,
        max_attempts=payload.max_attempts, clear_max_attempts=payload.clear_max_attempts,
        exempt=payload.exempt, request_revision=payload.request_revision, reason=payload.reason,
    )
    if not ok:
        raise HTTPException(422, err)
    return {"ok": True}


class AssignmentUpdatePayload(BaseModel):
    deadline: str | None = None
    clear_deadline: bool = False
    max_attempts: int | None = None
    reason: str = ""


@router.put("/{class_id}/assignments/{assignment_id}")
def update_assignment(class_id: int, assignment_id: int, payload: AssignmentUpdatePayload,
                      user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = _owned(db, user, class_id)
    deadline = asg_svc.parse_deadline(payload.deadline)
    if payload.deadline and deadline is None:
        raise HTTPException(422, "Hạn nộp không đúng định dạng.")
    ok, err = cw_svc.update_assignment(
        db, user, klass, assignment_id,
        deadline=deadline, clear_deadline=payload.clear_deadline,
        max_attempts=payload.max_attempts, reason=payload.reason,
    )
    if not ok:
        raise HTTPException(422, err)
    return {"ok": True}


@router.post("/{class_id}/assignments/{assignment_id}/remind")
def remind_missing(class_id: int, assignment_id: int,
                   user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = _owned(db, user, class_id)
    count, err = cw_svc.remind_missing(db, user, klass, assignment_id)
    if err:
        raise HTTPException(422, err)
    return {"ok": True, "reminded": count}


class WithdrawPayload(BaseModel):
    reason: str = ""


@router.post("/{class_id}/assignments/{assignment_id}/withdraw")
def withdraw_assignment(class_id: int, assignment_id: int, payload: WithdrawPayload,
                        user: User = Depends(teacher_only), db: OrmSession = Depends(get_db)):
    klass = _owned(db, user, class_id)
    ok, err = cw_svc.withdraw_assignment(db, user, klass, assignment_id, payload.reason)
    if not ok:
        raise HTTPException(422, err)
    return {"ok": True}


@router.get("/{class_id}/report.xlsx")
def class_report_xlsx(class_id: int, user: User = Depends(teacher_only),
                      db: OrmSession = Depends(get_db)):
    """Xuất bảng điểm lớp ra Excel — khớp hoàn toàn số liệu báo cáo lớp và CSV."""
    import io
    from urllib.parse import quote

    from fastapi.responses import StreamingResponse

    from app.services import report as report_svc

    klass = _owned(db, user, class_id)
    r = report_svc.class_report(db, klass)

    wb = Workbook()
    ws = wb.active
    ws.title = "Bang diem"
    head = ["Học sinh", "Email", "Số bài đã nộp", "Số lượt nộp",
            "Quá hạn chưa nộp", "Điểm trung bình", "Phút học", "Cần hỗ trợ"]
    ws.append(head)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="35664B")
        cell.alignment = Alignment(horizontal="center")

    for row in r["rows"]:
        student = row["student"]
        ws.append([
            report_svc.csv_safe(student.full_name or student.email),
            report_svc.csv_safe(student.email),
            row["submitted_assignments"], row["attempts"], row["overdue_missing"],
            row["avg"], row["minutes"],
            report_svc.csv_safe("; ".join(row["reasons"]) if row["needs_help"] else ""),
        ])
    widths = [26, 28, 14, 12, 16, 15, 10, 26]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w
    ws.append([])
    ws.append(["Điểm trung bình lớp", "", "", "", "", r["class_avg"], "", ""])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    ascii_name = f"bang-diem-lop-{klass.id}.xlsx"
    pretty = f"bang-diem-{klass.name.replace(' ', '-')}.xlsx"
    return StreamingResponse(
        buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition":
                 f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(pretty)}"},
    )


@router.get("/{class_id}/report.csv")
def class_report_csv(class_id: int, user: User = Depends(teacher_only),
                     db: OrmSession = Depends(get_db)):
    """Xuất bảng điểm lớp dạng CSV ngay dưới /api để giao diện Next.js tải trực tiếp."""
    from urllib.parse import quote

    from fastapi.responses import Response

    from app.services import report as report_svc

    klass = _owned(db, user, class_id)
    csv_text = report_svc.class_csv(db, klass)
    ascii_name = f"bang-diem-lop-{klass.id}.csv"
    pretty = f"bang-diem-{klass.name.replace(' ', '-')}.csv"
    return Response(
        content=("\ufeff" + csv_text).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition":
                 f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(pretty)}"},
    )
