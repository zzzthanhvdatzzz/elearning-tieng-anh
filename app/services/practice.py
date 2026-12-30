"""services/practice.py — F9/UC-05: luyện tập trắc nghiệm và chấm tự động.

Tách rõ:
- Tự luyện (`assignment_id is None`, `source='self'`): mở bài không sinh nhiệm vụ lớp,
  không trừ lượt bài giao chính thức của giáo viên.
- Bài giao chính thức (`assignment_id` truyền tường minh, `source='teacher'|'legacy'`):
  dùng bản chốt đề (`question_snapshot`, `materials`), hạn và lượt hiệu lực theo từng học sinh.
"""
from __future__ import annotations

import json
from datetime import datetime
from types import SimpleNamespace

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from app.models import (
    Answer,
    Assignment,
    AssignmentQuestion,
    Question,
    Submission,
    User,
)
from app.services import assignments as asg_svc
from app.services.learning import lesson_detail
from app.services.placement import active_class
from app.services.scoring import auto_score, days_late, grade_mcq, with_late_penalty

DEFAULT_MAX_ATTEMPTS = 3  # BR7: cấu hình mặc định của bài tự luyện


def lesson_questions(db: OrmSession, lesson_id: int) -> list[Question]:
    return list(
        db.execute(
            select(Question).where(Question.lesson_id == lesson_id).order_by(Question.order_no)
        ).scalars()
    )


def _deserialize_questions(raw: str) -> list[SimpleNamespace]:
    return [SimpleNamespace(**q) for q in json.loads(raw)]


def assigned_questions(db: OrmSession, assignment: Assignment) -> list:
    # Ưu tiên bản chốt đề tại thời điểm giáo viên phát hành (Ca 04: sửa ngân hàng không làm lệch đề đang giao).
    if assignment.question_snapshot:
        return _deserialize_questions(assignment.question_snapshot)
    rows = list(db.scalars(select(Question).join(
        AssignmentQuestion, AssignmentQuestion.question_id == Question.id,
    ).where(AssignmentQuestion.assignment_id == assignment.id,
            Question.lesson_id == assignment.lesson_id).order_by(AssignmentQuestion.order_no)))
    return rows if rows else lesson_questions(db, assignment.lesson_id)


def _find_self_assignment(db: OrmSession, klass, lesson) -> Assignment | None:
    return db.execute(
        select(Assignment).where(
            Assignment.class_id == klass.id,
            Assignment.kind == "practice",
            Assignment.lesson_id == lesson.id,
            Assignment.source == "self",
        ).order_by(Assignment.id.desc())
    ).scalars().first()


def ensure_practice_assignment(db: OrmSession, klass, lesson, questions: list[Question]) -> Assignment:
    """Tạo hoặc lấy bản ghi tự luyện (source='self') — không hiện trong danh sách bài giao lớp."""
    assignment = _find_self_assignment(db, klass, lesson)
    if assignment is not None:
        return assignment

    assignment = Assignment(
        class_id=klass.id,
        teacher_id=klass.teacher_id,
        source="self",
        status="published",
        policy="best",
        kind="practice",
        lesson_id=lesson.id,
        title=f"Tự luyện — {lesson.title}",
        max_attempts=DEFAULT_MAX_ATTEMPTS,
        weight_auto=1.0,
        weight_teacher=0.0,
    )
    db.add(assignment)
    db.flush()
    for i, q in enumerate(questions, start=1):
        db.add(AssignmentQuestion(assignment_id=assignment.id, question_id=q.id, order_no=i))
    db.commit()
    return assignment


def practice_state(db: OrmSession, student: User, lesson_id: int | None,
                   assignment_id: int | None = None, *, allow_withdrawn: bool = False) -> dict | None:
    """Trả None nếu bài không thuộc khối lớp / học sinh không thuộc danh sách nhận bài."""
    klass = active_class(db, student.id)
    detail = lesson_detail(db, student, lesson_id) if lesson_id is not None else None
    if klass is None or (lesson_id is not None and detail is None):
        return None
    lesson = detail["lesson"] if detail is not None else None
    if lesson is None and assignment_id is None:
        return None

    if assignment_id is None:
        questions = lesson_questions(db, lesson.id)
        if not questions:
            return None
        assignment = _find_self_assignment(db, klass, lesson)
        is_self = True
        eff_max = assignment.max_attempts if assignment is not None else DEFAULT_MAX_ATTEMPTS
        eff_deadline = None
    else:
        assignment = (
            asg_svc.assignment_for_lesson(
                db, assignment_id, klass, lesson, "practice", student_id=student.id, allow_withdrawn=allow_withdrawn,
            ) if lesson is not None else db.get(Assignment, assignment_id)
        )
        if lesson is None:
            if (assignment is None or not assignment.standalone_practice or assignment.class_id != klass.id
                    or not asg_svc.is_recipient(db, assignment, student.id)
                    or (not allow_withdrawn and assignment.status != "published")):
                return None
            lesson = SimpleNamespace(id=None, title=assignment.title, audio_url=None)
        if assignment is None:
            return None
        questions = assigned_questions(db, assignment)
        if not questions:
            return None
        is_self = assignment.source == "self"
        eff_max = asg_svc.effective_max_attempts(db, assignment, student.id)
        eff_deadline = asg_svc.effective_deadline(db, assignment, student.id)

    all_subs = list(db.scalars(
        select(Submission)
        .where(Submission.assignment_id == assignment.id, Submission.student_id == student.id)
        .order_by(Submission.attempt_no.asc(), Submission.id.asc())
    )) if assignment is not None else []
    valid = asg_svc.valid_submissions(all_subs)
    used = len(valid)
    last = valid[-1] if valid else (all_subs[-1] if all_subs else None)

    materials_raw = None
    if assignment is not None and assignment.materials:
        try:
            materials_raw = json.loads(assignment.materials)
        except json.JSONDecodeError:
            materials_raw = None

    return {
        "lesson": lesson,
        "reading": (materials_raw.get("reading") if materials_raw is not None else (detail["content"].get("reading") if detail else None)),
        "audio_url": (materials_raw.get("audio_url") if materials_raw is not None else lesson.audio_url),
        "questions": questions,
        "assignment": assignment,
        "is_self": is_self,
        "max_attempts": eff_max,
        "deadline": eff_deadline,
        "policy": assignment.policy if assignment is not None else "best",
        "hide_answers": bool(assignment and assignment.review_after_last_attempt),
        "attempts_used": used,
        "attempts_left": max(0, eff_max - used),
        "last": last,
    }


def practice_materials(state: dict) -> dict:
    questions = state["questions"]
    listening_numbers = [
        i for i, question in enumerate(questions, 1)
        if question.skill == "listening" or question.prompt.lstrip().startswith("[Audio]")
    ]
    reading_numbers = [i for i, question in enumerate(questions, 1) if question.skill == "reading"]
    audio_url = state.get("audio_url", state["lesson"].audio_url)
    standalone = state["assignment"] is not None and state["assignment"].standalone_practice
    return {
        "audio_url": audio_url if listening_numbers or standalone else None,
        "listening_questions": listening_numbers,
        "reading": state["reading"] if reading_numbers or standalone else None,
        "reading_questions": reading_numbers,
    }


def question_snapshot(questions) -> str:
    return json.dumps([{"id": q.id, "prompt": q.prompt, "options": q.options, "correct_key": q.correct_key,
                        "explanation": q.explanation, "skill": q.skill} for q in questions], ensure_ascii=False)


def snapshot_questions(submission, fallback):
    return (_deserialize_questions(submission.question_snapshot)
            if submission.question_snapshot is not None else fallback)


def submit_practice(
    db: OrmSession, student: User, lesson_id: int | None, answers: dict[int, str],
    assignment_id: int | None = None, *, request_id: str | None = None,
) -> tuple[Submission | None, str | None]:
    # Khóa người dùng trước khi kiểm tra số lượt và ghi bài nộp (chống nộp đúp).
    db.execute(update(User).where(User.id == student.id).values(id=student.id))
    state = practice_state(db, student, lesson_id, assignment_id)
    if state is None:
        return None, "Không tìm thấy bài học."
    assignment = state["assignment"]
    if assignment is None:
        klass = active_class(db, student.id)
        assignment = ensure_practice_assignment(db, klass, state["lesson"], state["questions"])

    clean_req = (request_id or "").strip()[:64] or None
    if clean_req:
        existing = db.scalar(select(Submission).where(
            Submission.assignment_id == assignment.id,
            Submission.student_id == student.id,
            Submission.request_id == clean_req,
        ))
        if existing is not None:
            return existing, None

    if assignment.status != "published":
        return None, "Bài giao này đã được giáo viên thu hồi."
    if state["attempts_left"] <= 0:
        return None, "Bạn đã hết lượt làm bài này."
    if not answers:
        return None, "Chưa có câu trả lời nào được gửi lên."

    questions = state["questions"]
    correct, detail = grade_mcq(answers, questions)
    raw = auto_score(correct, len(questions))

    eff_deadline = asg_svc.effective_deadline(db, assignment, student.id)
    late = days_late(datetime.utcnow(), eff_deadline)
    final = with_late_penalty(raw, late)

    last_no = db.scalar(
        select(Submission.attempt_no)
        .where(Submission.assignment_id == assignment.id, Submission.student_id == student.id)
        .order_by(Submission.attempt_no.desc()).limit(1)
    ) or 0

    submission = Submission(
        assignment_id=assignment.id,
        student_id=student.id,
        attempt_no=last_no + 1,
        request_id=clean_req,
        status="graded",
        auto_score=raw,
        question_snapshot=question_snapshot(questions),
        final_score=final,
        late_days=late,
        graded_at=datetime.utcnow(),
    )
    db.add(submission)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        if clean_req:
            existing = db.scalar(select(Submission).where(
                Submission.assignment_id == assignment.id,
                Submission.student_id == student.id,
                Submission.request_id == clean_req,
            ))
            if existing is not None:
                return existing, None
        raise

    for d in detail:
        if d["choice"]:
            db.add(Answer(submission_id=submission.id, question_id=d["question_id"],
                          choice=d["choice"], is_correct=d["is_correct"]))
    db.commit()
    db.refresh(submission)
    from app.services import badges

    badges.evaluate_badges(db, student)
    return submission, None


def answers_hidden(assignment: Assignment | None, attempts_left: int) -> bool:
    return bool(assignment and assignment.review_after_last_attempt and attempts_left > 0)


def submission_review(db: OrmSession, submission: Submission) -> list[dict]:
    """Chi tiết từng câu để hiện sau khi nộp: đã chọn gì, đáp án, giải thích."""
    assignment = db.get(Assignment, submission.assignment_id)
    if assignment is None:
        return []
    by_id = {q.id: q for q in snapshot_questions(submission,
             assigned_questions(db, assignment) if submission.question_snapshot is None else [])}
    ans_map = {
        a.question_id: a for a in db.execute(
            select(Answer).where(Answer.submission_id == submission.id)
        ).scalars()
    }
    return [
        {
            "question": q,
            "choice": ans_map[qid].choice if qid in ans_map else "",
            "is_correct": ans_map[qid].is_correct if qid in ans_map else False,
        }
        for qid, q in by_id.items()
    ]


def history(db: OrmSession, student: User, lesson_id: int | None, assignment_id: int | None = None) -> list[Submission]:
    klass = active_class(db, student.id)
    if klass is None:
        return []
    if assignment_id is not None:
        assignment = db.scalar(select(Assignment).where(
            Assignment.id == assignment_id, Assignment.class_id == klass.id,
            Assignment.kind.in_(Assignment.QUIZ_KINDS), Assignment.lesson_id == lesson_id,
        ))
    else:
        assignment = db.scalar(select(Assignment).where(
            Assignment.class_id == klass.id, Assignment.kind == "practice",
            Assignment.lesson_id == lesson_id, Assignment.source == "self",
        ))
    if assignment is None:
        return []
    return list(
        db.execute(
            select(Submission)
            .where(Submission.assignment_id == assignment.id, Submission.student_id == student.id)
            .order_by(Submission.attempt_no.desc())
        ).scalars()
    )
