"""services/grading.py — chấm bài tự luận/bài nói bằng rubric 4 tiêu chí (BR6, AC12.2).

Bài viết và bài nói dùng cùng thang 4×2,5 và cùng quy tắc bắt buộc nhận xét, chỉ khác
tên tiêu chí. Công thức trộn điểm lấy theo trọng số của assignment, không hard-code 0,7/0,3.

Quy tắc chấm lại: bài đã chấm bị khoá. Giáo viên phải "mở lại" kèm lý do (lưu vào audit log),
sau đó mới chấm lại được — nhờ vậy không có chuyện sửa điểm âm thầm.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session as OrmSession

from app.models import Assignment, RubricScore, Submission, User
from app.services import audit, storage
from app.services.scoring import final_score, rubric_total, with_late_penalty

RUBRIC_CRITERIA = ["task", "grammar", "vocab", "coherence"]
RUBRIC_LABELS = {
    "task": "Hoàn thành yêu cầu đề",
    "grammar": "Ngữ pháp",
    "vocab": "Từ vựng",
    "coherence": "Liên kết câu",
}

SPEAKING_CRITERIA = ["task", "pronunciation", "fluency", "vocab"]
SPEAKING_LABELS = {
    "task": "Hoàn thành yêu cầu đề",
    "pronunciation": "Phát âm",
    "fluency": "Độ trôi chảy",
    "vocab": "Từ vựng",
}
MIN_COMMENT_BELOW = 5.0


def criteria_for(kind: str) -> tuple[list[str], dict[str, str]]:
    if kind == "speaking":
        return SPEAKING_CRITERIA, SPEAKING_LABELS
    return RUBRIC_CRITERIA, RUBRIC_LABELS


def final_for(assignment: Assignment, auto: float | None, teacher: float | None) -> float | None:
    """Trọng số lấy từ assignment: bài chỉ có tự động → 1.0/0.0, bài chỉ có giáo viên → 0.0/1.0.

    Bài trộn dùng đúng 0,7/0,3 (BR6). Thiếu một phần thì trả None — không có điểm cuối.
    """
    if assignment.weight_teacher <= 0:
        return auto
    if assignment.weight_auto <= 0:
        return teacher
    return final_score(auto, teacher, assignment.weight_auto, assignment.weight_teacher)


def lock_submission(db, submission):
    """Cùng thứ tự khóa với nộp bài và chuyển lớp, kể cả trên SQLite."""
    db.execute(update(User).where(User.id == submission.student_id).values(id=User.id))
    db.refresh(submission, with_for_update=True)


def rubric_error(rubric, criteria, labels, comment):
    if set(rubric) != set(criteria):
        missing = [labels.get(c, c) for c in criteria if c not in rubric]
        return f"Cần chấm đủ bốn tiêu chí. Còn thiếu: {', '.join(missing) or 'không rõ'}."
    if any(type(v) not in (int, float) or not 0 <= v <= 2.5 for v in rubric.values()):
        return "Mỗi tiêu chí cho điểm từ 0 đến 2,5."
    if not isinstance(comment, str):
        return "Nhận xét phải là văn bản."
    if rubric_total(list(rubric.values())) < MIN_COMMENT_BELOW and not comment.strip():
        return "Điểm dưới trung bình nên bắt buộc nhập nhận xét cho học sinh."
    return None


def grading_context(db, sub):
    from app.services.assignments import deadline_label, effective_deadline

    assignment = db.get(Assignment, sub.assignment_id)
    deadline = effective_deadline(db, assignment, sub.student_id) if assignment.kind != "placement" else None
    previous = db.scalar(select(RubricScore.comment).join(Submission).where(
        Submission.student_id == sub.student_id, Submission.assignment_id == sub.assignment_id,
        Submission.attempt_no < sub.attempt_no, Submission.status == "graded",
        RubricScore.comment != "",
    ).order_by(Submission.attempt_no.desc()).limit(1))
    # Bước 0,25 trên biểu mẫu. Tính cả bản xem trước ở đây để làm tròn giống lúc lưu.
    preview = []
    for i in range(41):
        raw = rubric_total([i / 4])
        score = final_for(assignment, sub.auto_score, raw)
        preview.append([raw, with_late_penalty(score, sub.late_days) if score is not None else None])
    return {
        "title": assignment.title, "prompt": assignment.instructions,
        "attempt_no": sub.attempt_no, "late_days": sub.late_days,
        "deadline": deadline_label(deadline) if deadline else None,
        "submitted_at": deadline_label(sub.submitted_at), "previous_feedback": previous,
        "preview": preview, "is_self": assignment.source == "self",
    }


def wait_hours(submission: Submission) -> int:
    return max(0, int((datetime.utcnow() - submission.submitted_at).total_seconds() // 3600))


def grade_submission(
    db: OrmSession,
    submission: Submission,
    rubric: dict[str, float],
    teacher: User,
    comment: str = "",
) -> tuple[Submission, str | None]:
    lock_submission(db, submission)
    assignment = db.get(Assignment, submission.assignment_id)
    from app.services.ownership import owns_submission
    if assignment is None or assignment.kind not in ("writing", "speaking") or not owns_submission(db, teacher, submission):
        return submission, "Không tìm thấy bài chấm thuộc lớp bạn."
    kind = assignment.kind
    criteria, labels = criteria_for(kind)

    if kind == "speaking" and not storage.has_audio(submission.audio_path):
        return submission, "Không thể chấm vì không có bản ghi hoặc không truy cập được tệp."
    if kind == "writing" and not submission.text_content.strip():
        return submission, "Không có nội dung bài viết để chấm."
    if submission.status != "awaiting_teacher":
        return submission, "Bài đã chấm hoặc không còn trong hàng chờ. Hãy kiểm tra lại."

    error = rubric_error(rubric, criteria, labels, comment)
    if error:
        return submission, error
    teacher_total = rubric_total([float(v) for v in rubric.values()])
    raw_final = final_for(assignment, submission.auto_score, teacher_total)
    if raw_final is None:
        return submission, "Thiếu thành phần điểm để tính tổng."

    # Chấm lại sau khi mở: xoá điểm cũ để không cộng dồn hai bộ tiêu chí
    db.execute(delete(RubricScore).where(RubricScore.submission_id == submission.id))
    for criterion, score in rubric.items():
        db.add(RubricScore(
            submission_id=submission.id,
            criterion=criterion,
            score=float(score),
            comment=comment.strip(),
            grader_id=teacher.id,
        ))

    # BR8: nộp muộn trừ 10%/ngày, tối đa 3 ngày; quá 3 ngày nhận 0.
    if submission.late_days:
        raw_final = with_late_penalty(raw_final, submission.late_days)
    submission.teacher_score = teacher_total
    submission.final_score = raw_final
    submission.status = "graded"
    submission.graded_by = teacher.id
    submission.graded_at = datetime.utcnow()

    from app.services import notify

    where = "bài nói" if kind == "speaking" else "bài viết"
    notify.push(db, submission.student_id,
                f"Bài đã được chấm: {assignment.title if assignment else 'bài tập'}",
                f"Điểm cuối: {raw_final}/10. Mở mục {where} để xem nhận xét của giáo viên.")
    audit.log(db, teacher, "grade", f"submission:{submission.id}",
              f"{kind} · điểm giáo viên {teacher_total} · cuối {raw_final}")
    db.commit()
    db.refresh(submission)
    return submission, None


def grade_writing(db: OrmSession, submission: Submission, rubric: dict[str, float],
                  teacher: User, comment: str = "") -> tuple[Submission, str | None]:
    if db.get(Assignment, submission.assignment_id).kind != "writing":
        return submission, "Không tìm thấy bài viết."
    return grade_submission(db, submission, rubric, teacher, comment)


def grade_speaking(db: OrmSession, submission: Submission, rubric: dict[str, float],
                   teacher: User, comment: str = "") -> tuple[Submission, str | None]:
    if db.get(Assignment, submission.assignment_id).kind != "speaking":
        return submission, "Không tìm thấy bài nói."
    return grade_submission(db, submission, rubric, teacher, comment)


def can_grade(db: OrmSession, teacher: User, submission: Submission) -> bool:
    """Giáo viên chỉ chấm bài của lớp mình phụ trách."""
    from app.services.ownership import owns_submission
    if submission.status != "awaiting_teacher" or not owns_submission(db, teacher, submission, ("writing", "speaking")):
        return False
    if db.get(Assignment, submission.assignment_id).kind == "speaking":
        return storage.has_audio(submission.audio_path)
    return bool(submission.text_content.strip())


def reopen(db: OrmSession, submission: Submission, teacher: User, reason: str) -> tuple[bool, str | None]:
    """Mở lại bài đã chấm để sửa điểm. Bắt buộc có lý do và ghi vào audit log."""
    from app.services.ownership import owns_submission
    lock_submission(db, submission)
    if not owns_submission(db, teacher, submission, ("writing", "speaking")):
        return False, "Không tìm thấy bài chấm thuộc lớp bạn."
    if submission.status != "graded":
        return False, "Chỉ mở lại được bài đã chấm."
    if db.get(Assignment, submission.assignment_id).kind == "speaking" and not storage.has_audio(submission.audio_path):
        return False, "Không thể chấm lại khi thiếu bản ghi. Điểm cũ được giữ nguyên."
    reason = (reason or "").strip()
    if len(reason) < 10:
        return False, "Cần ghi lý do mở lại (ít nhất 10 ký tự) để lưu vào nhật ký."

    old = submission.final_score
    submission.status = "awaiting_teacher"
    submission.final_score = submission.teacher_score = None
    db.execute(delete(RubricScore).where(RubricScore.submission_id == submission.id))
    submission.graded_by = None
    submission.graded_at = None
    audit.log(db, teacher, "reopen", f"submission:{submission.id}",
              f"điểm cũ {old} · lý do: {reason}")
    from app.services import notify

    notify.push(db, submission.student_id, "Bài của bạn được mở lại để chấm lại",
                f"Lý do giáo viên ghi: {reason}")
    db.commit()
    return True, None


def rubric_of(db: OrmSession, submission_id: int) -> dict[str, float]:
    rows = db.execute(select(RubricScore).where(RubricScore.submission_id == submission_id)).scalars()
    return {r.criterion: r.score for r in rows}


def feedback_of(db: OrmSession, submission_id: int) -> str:
    row = db.execute(
        select(RubricScore).where(RubricScore.submission_id == submission_id).limit(1)
    ).scalar_one_or_none()
    return row.comment if row else ""
