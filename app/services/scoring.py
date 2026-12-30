"""services/scoring.py — TOÀN BỘ công thức điểm và chấm bài tự động (V4 hỗ trợ 4 dạng câu hỏi).

Service thuần: không biết HTTP, không đọc DB → test bằng dict/SimpleNamespace.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime

# Ngưỡng xếp trình độ (mục 3.9)
CEFR_THRESHOLDS = ((8.0, "B2"), (6.0, "B1"), (4.0, "A2"), (0.0, "A1"))
CEFR_ORDER = ["A1", "A2", "B1", "B2"]


def auto_score(correct: int, total: int) -> float:
    """BR5: điểm tự động = 10 × số câu đúng / tổng số câu, làm tròn 1 chữ số thập phân."""
    if total <= 0:
        return 0.0
    return round(10 * correct / total, 1)


def _norm_text(value: object) -> str:
    text = re.sub(r"\s+", " ", str(value or "").strip()).casefold()
    return text.rstrip(". ") if text.endswith(".") and len(text.rstrip(". ")) > 0 else text


def _parse_payload(raw: object) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}


def _norm_tf(value: object) -> str:
    raw = str(value or "").strip().upper()
    if raw in ("T", "TRUE", "A", "1", "YES"):
        return "T"
    if raw in ("F", "FALSE", "B", "0", "NO"):
        return "F"
    return ""


def _parse_matching_answer(value: object) -> dict[str, str]:
    if isinstance(value, dict):
        return {str(k).strip(): str(v).strip() for k, v in value.items() if str(k).strip()}
    if isinstance(value, str) and value.strip().startswith("{"):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return {str(k).strip(): str(v).strip() for k, v in parsed.items() if str(k).strip()}
        except json.JSONDecodeError:
            pass
    return {}


def public_question_payload(q) -> dict:
    """Dữ liệu câu hỏi gửi ra client — KHÔNG bao giờ gửi đáp án đúng."""
    qtype = getattr(q, "qtype", "mcq") or "mcq"
    opts = json.loads(q.options or "[]") if isinstance(q.options, str) else list(q.options or [])
    out = {
        "id": q.id,
        "qtype": qtype,
        "skill": getattr(q, "skill", "grammar"),
        "prompt": q.prompt,
        "options": opts,
    }
    if qtype == "true_false" and not opts:
        out["options"] = ["True", "False"]
    elif qtype == "matching":
        payload = _parse_payload(getattr(q, "answer_payload", None))
        pairs = payload.get("pairs") or []
        left = [str(p[0]) for p in pairs if isinstance(p, (list, tuple)) and len(p) == 2]
        right = [str(p[1]) for p in pairs if isinstance(p, (list, tuple)) and len(p) == 2]
        # Trộn ổn định theo nội dung để cột phải không nằm đúng thứ tự 1-1 với cột trái.
        right_shuffled = sorted(
            right,
            key=lambda item: hashlib.sha256(f"{q.id}:{item}".encode()).hexdigest(),
        )
        if right_shuffled == right and len(right_shuffled) > 1:
            right_shuffled = right_shuffled[1:] + right_shuffled[:1]
        out["matching"] = {"left": left, "right": right_shuffled}
    return out


def canonical_answer_display(q) -> str:
    """Chuỗi đáp án chuẩn để hiển thị ở phần xem lại (khi không bị ẩn đáp án)."""
    qtype = getattr(q, "qtype", "mcq") or "mcq"
    if qtype == "true_false":
        return "True" if (q.correct_key or "").upper() == "T" else "False"
    if qtype == "fill_blank":
        payload = _parse_payload(getattr(q, "answer_payload", None))
        accepted = payload.get("accepted") or ([q.correct_key] if q.correct_key else [])
        return " / ".join(str(x) for x in accepted if str(x).strip())
    if qtype == "matching":
        payload = _parse_payload(getattr(q, "answer_payload", None))
        pairs = payload.get("pairs") or []
        return "; ".join(f"{p[0]} → {p[1]}" for p in pairs if isinstance(p, (list, tuple)) and len(p) == 2)
    return (q.correct_key or "").upper()


def format_student_response(q, choice: str, response_text: str | None) -> str:
    qtype = getattr(q, "qtype", "mcq") or "mcq"
    if qtype == "true_false":
        if choice == "T":
            return "True"
        if choice == "F":
            return "False"
        return ""
    if qtype == "fill_blank":
        return (response_text or "").strip()
    if qtype == "matching":
        mapping = _parse_matching_answer(response_text)
        return "; ".join(f"{k} → {v}" for k, v in mapping.items()) if mapping else ""
    return choice


def grade_questions(answers: dict[int, object], questions) -> tuple[int, list[dict]]:
    """Chấm tự động cả 4 dạng: mcq, true_false, fill_blank, matching."""
    correct = 0
    detail: list[dict] = []
    for q in questions:
        qtype = getattr(q, "qtype", "mcq") or "mcq"
        raw = answers.get(q.id)

        if qtype == "true_false":
            chosen = _norm_tf(raw)
            expected = _norm_tf(q.correct_key)
            is_ok = bool(chosen and chosen == expected)
            correct += int(is_ok)
            detail.append({"question_id": q.id, "choice": chosen, "response_text": None, "is_correct": is_ok})

        elif qtype == "fill_blank":
            text = str(raw or "").strip()
            payload = _parse_payload(getattr(q, "answer_payload", None))
            accepted = payload.get("accepted") or ([q.correct_key] if q.correct_key else [])
            norm_accepted = {_norm_text(a) for a in accepted if str(a).strip()}
            is_ok = bool(text) and _norm_text(text) in norm_accepted
            correct += int(is_ok)
            short = ("OK" if is_ok else "TXT") if text else ""
            detail.append({
                "question_id": q.id,
                "choice": short,
                "response_text": text or None,
                "is_correct": is_ok,
            })

        elif qtype == "matching":
            mapping = _parse_matching_answer(raw)
            payload = _parse_payload(getattr(q, "answer_payload", None))
            pairs = [p for p in (payload.get("pairs") or []) if isinstance(p, (list, tuple)) and len(p) == 2]
            expected_map = {_norm_text(p[0]): _norm_text(p[1]) for p in pairs}
            submitted_norm = {_norm_text(k): _norm_text(v) for k, v in mapping.items()}
            is_ok = bool(expected_map) and all(submitted_norm.get(k) == v for k, v in expected_map.items())
            correct += int(is_ok)
            resp_json = json.dumps(mapping, ensure_ascii=False) if mapping else None
            detail.append({
                "question_id": q.id,
                "choice": "MATCH" if mapping else "",
                "response_text": resp_json,
                "is_correct": is_ok,
            })

        else:  # mcq (mặc định)
            chosen = str(raw or "").strip().upper()[:1]
            is_ok = bool(chosen) and chosen == (q.correct_key or "").strip().upper()
            correct += int(is_ok)
            detail.append({"question_id": q.id, "choice": chosen, "response_text": None, "is_correct": is_ok})

    return correct, detail


def grade_mcq(answers: dict[int, object], questions) -> tuple[int, list[dict]]:
    """Giữ tên hàm cũ để tương thích mọi lời gọi & kiểm thử trước đây."""
    return grade_questions(answers, questions)


def with_late_penalty(score: float, days_late: int) -> float:
    """BR8: trừ 10 % mỗi ngày, tối đa ba ngày; quá ba ngày nhận 0."""
    if days_late <= 0:
        return score
    if days_late > 3:
        return 0.0
    return round(score * (1 - 0.1 * days_late), 1)


def days_late(submitted_at: datetime | None, deadline: datetime | None) -> int:
    if not deadline or not submitted_at or submitted_at <= deadline:
        return 0
    delta = submitted_at - deadline
    days = delta.days
    if delta.seconds or delta.microseconds:
        days += 1  # trễ 1 giây vẫn tính là trễ 1 ngày
    return days


def final_score(
    auto: float | None, teacher: float | None, weight_auto: float = 0.7, weight_teacher: float = 0.3
) -> float | None:
    """BR6: điểm cuối = 0,7 × tự động + 0,3 × giáo viên."""
    if auto is None or teacher is None:
        return None
    return round(weight_auto * auto + weight_teacher * teacher, 1)


def cefr_from_score(score: float) -> str:
    """0–3,9 A1 · 4,0–5,9 A2 · 6,0–7,9 B1 · 8,0–10 B2."""
    for lower, level in CEFR_THRESHOLDS:
        if score >= lower:
            return level
    return "A1"


def placement_total(mcq: float, writing: float | None) -> float | None:
    """Điểm xếp trình độ = 0,7 × trắc nghiệm + 0,3 × bài viết (mục 3.9)."""
    if writing is None:
        return None
    return round(0.7 * mcq + 0.3 * writing, 1)


def adjust_level(level: str, delta: int) -> str:
    """Giáo viên điều chỉnh ±1 bậc, không vượt khung A1–B2."""
    if level not in CEFR_ORDER:
        return level
    idx = CEFR_ORDER.index(level)
    return CEFR_ORDER[max(0, min(len(CEFR_ORDER) - 1, idx + delta))]


def rubric_total(scores: list[float]) -> float:
    """Rubric 4 tiêu chí, mỗi tiêu chí 0–2,5 → tổng thang 10."""
    total = sum(scores)
    return round(min(10.0, max(0.0, total)), 1)
