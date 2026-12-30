"""services/admin.py — F2 (tài khoản) và F15 (import câu hỏi từ Excel).

Import kiểm tra TỪNG DÒNG: dòng sai bị bỏ qua và báo lý do, dòng đúng vẫn vào CSDL.
Đó là AC15.2 — nhập 235/240 dòng hợp lệ, 5 dòng lỗi để tải về xem.
"""
from __future__ import annotations

import io
import json

from openpyxl import load_workbook
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as OrmSession

from app.models import Lesson, Question, User
from app.services.security import hash_password, revoke_all_sessions

ROLES = ("student", "teacher", "admin")
IMPORT_COLUMNS = ["skill", "prompt", "option_a", "option_b", "option_c", "option_d",
                  "correct_key", "explanation"]
SKILLS = ("grammar", "reading", "listening", "vocab", "phonetics", "writing", "speaking", "mixed")
QTYPES = ("mcq", "true_false", "fill_blank", "matching")


# ------------------------------------------------------------------ tài khoản


def list_users(db: OrmSession, role: str | None = None, q: str = "") -> list[User]:
    stmt = select(User).where(User.role.in_(ROLES)).order_by(User.created_at.desc())
    if role in ROLES:
        stmt = stmt.where(User.role == role)
    if q.strip():
        needle = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(User.email.ilike(needle), User.full_name.ilike(needle)))
    return list(db.execute(stmt).scalars())


def create_user(db: OrmSession, email: str, full_name: str, role: str,
                password: str) -> tuple[User | None, str | None]:
    email = email.strip().lower()
    from app.services.security import valid_email
    if not valid_email(email): return None, "Email không hợp lệ."
    if role not in ROLES:
        return None, "Vai trò không hợp lệ."
    if len(password) < 8:
        return None, "Mật khẩu phải có ít nhất 8 ký tự."
    if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
        return None, "Email này đã được đăng ký."
    user = User(email=email, password_hash=hash_password(password),
                full_name=full_name.strip(), role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, None


def set_active(db: OrmSession, user_id: int, active: bool,
               actor: "User | None" = None) -> tuple[User | None, str | None]:
    user = db.get(User, user_id)
    if user is None:
        return None, "Không tìm thấy tài khoản."
    user.is_active = active
    db.commit()
    if not active:
        # US2/AC2: khoá tài khoản thì mọi phiên đang mở phải chết ngay
        revoke_all_sessions(db, user_id)
    from app.services import audit

    audit.log(db, actor, "user_unlock" if active else "user_lock",
              f"user:{user_id}", f"{user.email} · {user.role}")
    db.commit()
    return user, None


def reset_password(db: OrmSession, user_id: int, new_password: str,
                   actor: "User | None" = None) -> tuple[User | None, str | None]:
    user = db.get(User, user_id)
    if user is None:
        return None, "Không tìm thấy tài khoản."
    if len(new_password) < 8:
        return None, "Mật khẩu phải có ít nhất 8 ký tự."
    user.password_hash = hash_password(new_password)
    db.commit()
    revoke_all_sessions(db, user_id)   # đổi mật khẩu → phiên cũ hết hiệu lực
    from app.services import audit

    audit.log(db, actor, "reset_password", f"user:{user_id}", f"{user.email}")
    db.commit()
    return user, None


def set_extra_roles(db: OrmSession, user_id: int, extra_roles: list[str],
                    actor: "User | None" = None) -> tuple[User | None, str | None]:
    """BR1: cấp/thu hồi vai trò bổ sung cho tài khoản (giữ nguyên vai trò chính)."""
    user = db.get(User, user_id)
    if user is None:
        return None, "Không tìm thấy tài khoản."
    cleaned: list[str] = []
    for item in extra_roles:
        r = str(item or "").strip().lower()
        if r not in ROLES:
            return None, f"Vai trò '{r}' không hợp lệ."
        if r == user.role:
            return None, "Vai trò bổ sung phải khác vai trò chính."
        if r not in cleaned:
            cleaned.append(r)
    user.extra_roles = ",".join(cleaned)
    from app.services import audit

    audit.log(db, actor, "role_update", f"user:{user_id}",
              f"{user.email} · extra_roles={user.extra_roles or 'none'}")
    db.commit()
    db.refresh(user)
    return user, None


# ------------------------------------------------------------------ import


def import_questions(
    db: OrmSession,
    lesson: Lesson,
    file_bytes: bytes,
    *,
    dry_run: bool = False,
    review_status: str = "approved",
) -> dict:
    """Đọc file .xlsx, kiểm tra trùng & xem thử (dry_run), thêm câu hỏi hợp lệ, báo lỗi theo từng dòng."""
    import re

    clean_status = "draft" if review_status == "draft" else "approved"
    try:
        wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        return {"added": 0, "valid_count": 0, "duplicates": [], "preview": [], "dry_run": dry_run,
                "errors": [{"row": 0, "reason": f"Không đọc được file Excel: {exc}"}]}

    ws = wb[wb.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    try:
        header = [str(c).strip().lower() if c is not None else "" for c in next(rows)]
    except StopIteration:
        return {"added": 0, "valid_count": 0, "duplicates": [], "preview": [], "dry_run": dry_run,
                "errors": [{"row": 0, "reason": "File rỗng."}]}

    missing = [c for c in IMPORT_COLUMNS if c not in header]
    if missing:
        return {"added": 0, "valid_count": 0, "duplicates": [], "preview": [], "dry_run": dry_run,
                "errors": [{"row": 1, "reason": "Thiếu cột: " + ", ".join(missing)}]}
    extra_cols = ["lesson_code", "qtype", "answer_payload", "source_ref"]
    index = {name: header.index(name) for name in [*IMPORT_COLUMNS, *extra_cols] if name in header}

    def _norm_prompt(text: str) -> str:
        return re.sub(r"\s+", " ", text.strip()).casefold()

    existing_rows = list(db.execute(
        select(Question.order_no, Question.prompt).where(Question.lesson_id == lesson.id)
    ).all())
    next_order = (max(r[0] for r in existing_rows) + 1) if existing_rows else 1
    seen_prompts = {_norm_prompt(r[1]) for r in existing_rows if r[1]}

    added, errors, duplicates, preview = 0, [], [], []
    valid_count = 0

    for offset, row in enumerate(rows, start=2):
        values = {name: row[i] if i < len(row) else None for name, i in index.items()}
        if not any(values.values()):
            continue  # dòng trống

        skill = str(values["skill"] or "").strip().lower()
        prompt = str(values["prompt"] or "").strip()
        qtype = str(values.get("qtype") or "mcq").strip().lower() or "mcq"
        key = str(values["correct_key"] or "").strip().upper()
        options = [str(values[f"option_{k}"]).strip() if values[f"option_{k}"] is not None else ""
                   for k in ("a", "b", "c", "d")]
        raw_payload = str(values.get("answer_payload") or "").strip()
        source_ref = str(values.get("source_ref") or "").strip()[:120] or None

        reason = None
        parsed_payload = None
        if values.get("lesson_code") and str(values["lesson_code"]).strip() != lesson.code:
            reason = "lesson_code không khớp bài học đã chọn"
        elif qtype not in QTYPES:
            reason = f"qtype phải là {', '.join(QTYPES)}"
        elif skill not in SKILLS:
            reason = f"skill '{skill}' không hợp lệ (phải là {', '.join(SKILLS)})"
        elif not prompt:
            reason = "thiếu nội dung câu hỏi"
        elif qtype == "mcq":
            if key not in ("A", "B", "C", "D"):
                reason = f"correct_key '{key}' phải là A/B/C/D"
            elif any(not o for o in options):
                reason = "thiếu một trong bốn lựa chọn"
        elif qtype == "true_false":
            if key not in ("T", "F", "TRUE", "FALSE"):
                reason = "correct_key cho true_false phải là T hoặc F"
            else:
                key = "T" if key in ("T", "TRUE") else "F"
                options = ["True", "False"]
        elif qtype == "fill_blank":
            accepted = [a.strip() for a in (raw_payload or str(values["correct_key"] or "")).split("|") if a.strip()]
            if not accepted:
                reason = "thiếu đáp án hợp lệ cho câu điền từ (cột correct_key hoặc answer_payload)"
            else:
                parsed_payload = json.dumps({"accepted": accepted}, ensure_ascii=False)
                options, key = [], ""
        elif qtype == "matching":
            try:
                obj = json.loads(raw_payload)
                pairs = obj.get("pairs") if isinstance(obj, dict) else None
                if not isinstance(pairs, list) or len(pairs) < 2:
                    reason = "matching cần answer_payload dạng {\"pairs\": [[từ, nghĩa], ...]}"
                else:
                    parsed_payload = json.dumps({"pairs": pairs}, ensure_ascii=False)
                    options, key = [], ""
            except (ValueError, TypeError):
                reason = "answer_payload JSON không hợp lệ cho câu nối từ"

        if reason:
            errors.append({"row": offset, "reason": reason})
            continue

        norm_p = _norm_prompt(prompt)
        if norm_p in seen_prompts:
            duplicates.append({"row": offset, "prompt": prompt[:120], "reason": "Trùng nội dung câu hỏi đã có"})
            continue
        seen_prompts.add(norm_p)

        valid_count += 1
        if len(preview) < 15:
            preview.append({"row": offset, "qtype": qtype, "skill": skill, "prompt": prompt[:120], "correct_key": key})

        if not dry_run:
            db.add(Question(
                lesson_id=lesson.id, qtype=qtype, skill=skill, prompt=prompt,
                options=json.dumps(options, ensure_ascii=False), correct_key=key,
                answer_payload=parsed_payload,
                explanation=str(values["explanation"] or "").strip(),
                review_status=clean_status, source_ref=source_ref,
                order_no=next_order,
            ))
            next_order += 1
            added += 1

    if not dry_run:
        db.commit()
    return {
        "added": added,
        "valid_count": valid_count,
        "duplicates": duplicates,
        "preview": preview,
        "errors": errors,
        "dry_run": dry_run,
        "review_status": clean_status,
    }
