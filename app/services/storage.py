"""services/storage.py — lưu audio bài nói trên đĩа, có chặn dung lượng (NFR7).

BR10: audio lưu tối đa một học kỳ, sau đó job dọn sẽ xoá (xem `purge_old_audio`).
"""
from __future__ import annotations

import secrets
from pathlib import Path

from app.db import BASE_DIR
from app.services import object_storage

UPLOAD_DIR = Path(BASE_DIR) / "data" / "uploads" / "speaking"
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXT = {".webm", ".ogg", ".mp3", ".m4a", ".wav"}


def save_audio(student_id: int, lesson_id: int, filename: str, data: bytes) -> tuple[str | None, str | None]:
    """Trả (đường_dẫn_tương_đối, lỗi). Đường dẫn lưu vào submissions.audio_path."""
    ext = Path(filename or "").suffix.lower() or ".webm"
    if ext not in ALLOWED_EXT:
        return None, f"Định dạng {ext} không hỗ trợ. Chấp nhận: {', '.join(sorted(ALLOWED_EXT))}"
    if not data:
        return None, "File rỗng."
    if len(data) > MAX_AUDIO_BYTES:
        return None, f"File vượt quá {MAX_AUDIO_BYTES // (1024 * 1024)} MB."

    folder = UPLOAD_DIR / str(student_id)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"lesson{lesson_id}-{secrets.token_hex(8)}{ext}"
    (folder / name).write_bytes(data)
    return f"speaking/{student_id}/{name}", None


def audio_response_path(relative: str) -> Path:
    return Path(BASE_DIR) / "data" / "uploads" / relative


def has_audio(path: str | None) -> bool:
    if not path:
        return False
    try:
        if object_storage.remote(path):
            metadata = object_storage.client().head_object(Bucket=object_storage.BUCKET, Key=path)
            return metadata["ContentLength"] > 0
        file = audio_response_path(path)
        return file.is_file() and file.stat().st_size > 0
    except Exception:
        # Không cho chấm khi kho tệp lỗi, vẫn giữ đường dẫn để thử lại.
        return False


def remove_audio(db, sub) -> bool:
    from app.services import notify

    if not sub.audio_path or not delete_audio_file(sub.audio_path):
        return False
    sub.audio_path = None
    if sub.status == "awaiting_teacher":
        sub.status = "audio_removed"
        notify.push(db, sub.student_id, f"Bản ghi bài nói #{sub.id} đã bị xoá",
                    f"Bài #{sub.assignment_id} chưa chấm. Em được trả lại một lượt để nộp bản ghi mới.")
    return True


def delete_audio_file(path):
    import logging
    try:
        if object_storage.remote(path):
            result=object_storage.delete(path)
            if result is False: raise OSError("remote removal failed")
        else:
            audio_response_path(path).unlink(missing_ok=True)
        return True
    except Exception:
        logging.getLogger(__name__).warning("Audio removal failed; reference retained for retry")
        return False


def purge_old_audio(db, days: int = 150) -> dict:
    """BR10: xoá audio cũ hơn một học kỳ. Gọi từ job tuần."""
    from datetime import datetime, timedelta

    from sqlalchemy import select

    from app.models import Submission

    cutoff = datetime.utcnow() - timedelta(days=days)
    removed = failed = 0
    rows = db.execute(
        select(Submission).where(Submission.audio_path.is_not(None),
                                 Submission.submitted_at < cutoff).with_for_update()
    ).scalars()
    for sub in rows:
        if not remove_audio(db, sub):
            failed += 1
            continue
        removed += 1
    db.commit()
    return {"removed": removed, "failed": failed}
