"""Upload and play private audio attached to an authored class assignment."""
import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session as OrmSession

from app.db import get_db
from app.models import Assignment, Class, User
from app.routers.api import api_user
from app.routers.api_teacher import teacher_only
from app.services import assignments, classwork_material, classes, object_storage
from app.services.placement import active_class
from app.services.security import has_role
from app.services.storage import MAX_AUDIO_BYTES, audio_response_path

router = APIRouter(prefix="/api", tags=["classwork-audio"])


class AudioUpload(BaseModel):
    filename: str
    size: int


def _prefix(db, teacher, class_id):
    if classes.owned_class(db, teacher, class_id) is None:
        raise HTTPException(404, "Không tìm thấy lớp.")
    return classwork_material.audio_prefix(teacher.id, class_id)


@router.post("/teacher/classes/{class_id}/assignment-audio/prepare")
def prepare_audio(class_id: int, payload: AudioUpload, teacher: User = Depends(teacher_only),
                  db: OrmSession = Depends(get_db)):
    prefix = _prefix(db, teacher, class_id)
    if not object_storage.enabled():
        raise HTTPException(409, "Kho lưu trữ trực tiếp chưa được cấu hình.")
    return object_storage.prepare(prefix, payload.filename, payload.size,
                                  classwork_material.AUDIO_EXTENSIONS, MAX_AUDIO_BYTES)


@router.post("/teacher/classes/{class_id}/assignment-audio")
def upload_audio(class_id: int, file: UploadFile = File(...), teacher: User = Depends(teacher_only),
                 db: OrmSession = Depends(get_db)):
    prefix = _prefix(db, teacher, class_id)
    if object_storage.enabled():
        raise HTTPException(409, "Hãy tải file qua kho lưu trữ trực tiếp.")
    return {"key": classwork_material.save_local_audio(
        prefix, file.filename or "", file.file.read(MAX_AUDIO_BYTES + 1),
    )}


@router.get("/assignments/{assignment_id}/audio")
def assignment_audio(assignment_id: int, user: User = Depends(api_user),
                     db: OrmSession = Depends(get_db)):
    assignment = db.get(Assignment, assignment_id)
    if assignment is None or not assignment.standalone_practice:
        raise HTTPException(404, "Không tìm thấy file nghe.")
    klass = db.get(Class, assignment.class_id)
    allowed = has_role(user, "teacher") and klass is not None and klass.teacher_id == user.id
    if not allowed and has_role(user, "student"):
        enrolled = active_class(db, user.id)
        allowed = (enrolled is not None and enrolled.id == assignment.class_id
                   and assignment.status == "published" and assignments.is_recipient(db, assignment, user.id))
    if not allowed:
        raise HTTPException(403, "Bạn không có quyền nghe file này.")
    key = json.loads(assignment.materials or "{}").get("audio_path")
    if not key:
        raise HTTPException(404, "Không tìm thấy file nghe.")
    if object_storage.remote(key):
        return object_storage.redirect(key)
    path = audio_response_path(key)
    if not path.is_file():
        raise HTTPException(404, "Không tìm thấy file nghe.")
    return FileResponse(path, media_type=object_storage.content_type(key), headers={"Cache-Control": "private, no-store"})
