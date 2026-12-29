"""Teacher-authored question content and private lesson-independent audio."""
import json
from pathlib import Path
from shutil import copyfile
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints

from app.models import Question
from app.services import object_storage
from app.services.storage import MAX_AUDIO_BYTES, audio_response_path

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".wav", ".ogg"}
AnswerText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class AuthoredQuestion(BaseModel):
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    options: list[AnswerText] = Field(min_length=4, max_length=4)
    correct_key: Literal["A", "B", "C", "D"]
    skill: Literal["grammar", "vocab", "reading", "listening"] = "grammar"
    explanation: str = Field(default="", max_length=2000)

    def question(self, order_no: int) -> Question:
        return Question(
            qtype="mcq", skill=self.skill, prompt=self.prompt,
            options=json.dumps(self.options, ensure_ascii=False),
            correct_key=self.correct_key, explanation=self.explanation.strip(), order_no=order_no,
        )


def audio_prefix(teacher_id: int, class_id: int) -> str:
    return f"classwork/{teacher_id}/{class_id}"


def save_local_audio(prefix: str, filename: str, data: bytes) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in AUDIO_EXTENSIONS or not 0 < len(data) <= MAX_AUDIO_BYTES:
        raise HTTPException(422, "Định dạng hoặc dung lượng tệp không hợp lệ")
    key = f"pending/{prefix}/{uuid4().hex}{extension}"
    path = audio_response_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return key


def attach_audio(prefix: str, key: str, assignment_id: int) -> str:
    verified = object_storage.final_key(prefix, key, AUDIO_EXTENSIONS)
    filename = Path(verified).name
    remote = f"media/{prefix}/{assignment_id}/{filename}"
    if object_storage.enabled():
        object_storage.promote(key, remote, MAX_AUDIO_BYTES)
        return remote
    source = audio_response_path(key)
    if not source.is_file() or not 0 < source.stat().st_size <= MAX_AUDIO_BYTES:
        raise HTTPException(422, "Chưa nhận được tệp tải lên")
    relative = f"{prefix}/{assignment_id}/{filename}"
    target = audio_response_path(relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    copyfile(source, target)
    return relative
