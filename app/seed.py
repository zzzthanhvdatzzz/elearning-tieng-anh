"""Seed dữ liệu chạy thử — idempotent, chạy lại không tạo trùng.

`.venv/bin/python -m app.seed`

Tạo: 1 quản trị, 2 giáo viên, 3 lớp, 1 Unit nội dung mẫu của lớp 8 và 25 câu
kiểm tra đầu vào (ngữ pháp 10, đọc 8, nghe 7) theo đúng mục 3.9.
"""
import json
import random
import string

from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from app.content_pack import load_sgk_data
from app.db import Base, SessionLocal, engine
from app.models import Class, Lesson, Question, Unit, User
from app.services.placement import PLACEMENT_LESSON_CODE, PLACEMENT_UNIT_CODE
from app.services.security import hash_password

SEED_PASSWORD = "matkhau123"

GRAMMAR = [
    ("My village ______ famous for its handicraft.", ["is", "are", "be", "been"], "A",
     "Chủ ngữ số ít 'My village' → dùng 'is'."),
    ("If it ______ tomorrow, we will stay at home.", ["rains", "will rain", "rained", "raining"], "A",
     "Mệnh đề if loại 1 dùng hiện tại đơn."),
    ("She has lived here ______ 2019.", ["since", "for", "in", "at"], "A",
     "'since' đi với mốc thời gian."),
    ("This is the museum ______ we visited last week.", ["which", "who", "whose", "where"], "A",
     "Đại từ quan hệ cho vật làm tân ngữ: which."),
    ("The streets are ______ than they were ten years ago.", ["cleaner", "cleanest", "clean", "more clean"], "A",
     "So sánh hơn với tính từ ngắn: cleaner."),
    ("We should ______ plastic bags to protect the environment.", ["reduce", "reducing", "reduced", "to reduce"], "A",
     "Sau 'should' là động từ nguyên thể."),
    ("A lot of trees ______ in our school last month.", ["were planted", "planted", "are planting", "plant"], "A",
     "Bị động quá khứ, chủ ngữ số nhiều."),
    ("Nam asked me ______ I had finished my homework.", ["if", "that", "what", "which"], "A",
     "Câu gián tiếp dạng yes/no dùng 'if'."),
    ("Would you mind ______ the window?", ["opening", "open", "to open", "opened"], "A",
     "'Would you mind + V-ing'."),
    ("This is ______ most beautiful temple in the region.", ["the", "a", "an", "Ø"], "A",
     "So sánh nhất cần mạo từ xác định 'the'."),
]


def _join_code(n=6) -> str:
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=n))


def ensure_users_and_classes(db: OrmSession) -> None:
    if db.execute(select(User).where(User.email == "admin@truong.edu.vn")).scalar_one_or_none():
        return
    admin = User(email="admin@truong.edu.vn", password_hash=hash_password(SEED_PASSWORD),
                 full_name="Quản trị hệ thống", role="admin")
    teacher = User(email="gv.an@truong.edu.vn", password_hash=hash_password(SEED_PASSWORD),
                   full_name="Nguyễn Thị An", role="teacher")
    db.add_all([admin, teacher])
    db.flush()
    db.add_all([
        Class(name="8A1 — Tiếng Anh", grade=8, join_code="8A1X21", teacher_id=teacher.id),
        Class(name="8A2 — Tiếng Anh", grade=8, join_code="8A2X22", teacher_id=teacher.id),
        Class(name="10A1 — Tiếng Anh", grade=10, join_code="10A1X2", teacher_id=teacher.id),
    ])
    db.commit()


def ensure_placement_content(db: OrmSession) -> None:
    """25 câu kiểm tra đầu vào: ngữ pháp 10, đọc 8, nghe 7 (mục 3.9)."""
    if db.execute(select(Lesson).where(Lesson.code == PLACEMENT_LESSON_CODE)).scalar_one_or_none():
        return
    unit = Unit(grade=0, code=PLACEMENT_UNIT_CODE, title="Bài kiểm tra đầu vào", order_no=0)
    db.add(unit)
    db.flush()
    placement = load_sgk_data()["placement"]
    lesson = Lesson(
        unit_id=unit.id,
        code=PLACEMENT_LESSON_CODE,
        title="Placement 25 câu + bài viết",
        skill="mixed",
        content=json.dumps({"reading": placement["reading"]}),
        audio_url=placement["audio_url"],
        transcript=placement["transcript"],
        order_no=0,
    )
    db.add(lesson)
    db.flush()

    for order, (prompt, options, _, explanation) in enumerate(GRAMMAR, start=1):
        # Grammar answers in the source bank are in slot A. Rotate the correct slot per question.
        pos = (order - 1) % 4
        rotated = options[1:pos + 1] + options[:1] + options[pos + 1:]
        db.add(Question(lesson_id=lesson.id, qtype="mcq", skill="grammar", order_no=order,
                        prompt=prompt, options=json.dumps(rotated), correct_key="ABCD"[pos],
                        explanation=explanation))

    bank = placement["reading_questions"] + placement["listening_questions"]
    for order, qdata in enumerate(bank, start=len(GRAMMAR) + 1):
        db.add(Question(lesson_id=lesson.id, qtype="mcq", order_no=order,
                        skill=qdata["skill"], prompt=qdata["prompt"],
                        options=json.dumps(qdata["options"], ensure_ascii=False),
                        correct_key=qdata["correct_key"], explanation=qdata["explanation"]))
    db.commit()


LESSON_SPECS = [
    ("U1-L1", "Getting Started — Our Local Environment", "vocab", 10,
     {"objectives": ["Nêu được 5 địa điểm trong khu vực sống",
                     "Dùng được thì hiện tại đơn miêu tả nơi chốn"],
      "vocab": [{"word": "market", "vi": "chợ"}, {"word": "temple", "vi": "đền, chùa"},
                {"word": "handicraft", "vi": "đồ thủ công"}, {"word": "pottery", "vi": "đồ gốm"}],
      "grammar": "Hiện tại đơn: S + V(s/es) — miêu tả đặc điểm nơi chốn."},
     "Our village is famous for its handicraft. Every Sunday, people go to the market..."),
    ("U1-L2", "A Closer Look 1 — Vocabulary", "vocab", 12,
     {"objectives": ["Mở rộng 8 từ về nghề truyền thống"],
      "vocab": [{"word": "artisan", "vi": "nghệ nhân"}, {"word": "workshop", "vi": "xưởng"},
                {"word": "carve", "vi": "chạm khắc"}, {"word": "weave", "vi": "dệt"}],
      "grammar": "Danh từ ghép: handicraft village, pottery workshop."}, None),
    ("U1-L3", "A Closer Look 2 — Grammar", "grammar", 12,
     {"objectives": ["Phân biệt thì hiện tại đơn và hiện tại tiếp diễn"],
      "grammar": "Hiện tại đơn: thói quen. Hiện tại tiếp diễn: đang diễn ra. "
                 "Dấu hiệu: every day / now, at the moment."}, None),
    ("U1-L4", "Communication — Asking the Way", "speaking", 10,
     {"objectives": ["Hỏi và chỉ đường trong khu vực sống"],
      "grammar": "Could you tell me how to get to ...? — Go straight, turn left at ..."}, None),
    ("U1-L5", "Skills 1 — Reading", "reading", 15,
     {"objectives": ["Đọc hiểu đoạn văn 150 từ về làng nghề"],
      "reading": "Duong Lam is an ancient village about 50 km from Hanoi. It is famous for "
                 "its old houses made of laterite and its traditional soy sauce. Visitors can "
                 "walk or cycle around the village while local families open their doors."}, None),
    ("U1-L6", "Skills 2 — Writing", "writing", 15,
     {"objectives": ["Viết đoạn 80 từ giới thiệu nơi mình sống"],
      "grammar": "Cấu trúc: câu chủ đề → 2–3 chi tiết → câu kết."}, None),
]


def ensure_demo_unit(db: OrmSession) -> None:
    """Unit 1 lớp 8 với 6 bài theo cấu trúc sách; idempotent theo mã bài."""
    unit = db.execute(select(Unit).where(Unit.code == "U1", Unit.grade == 8)).scalar_one_or_none()
    if unit is None:
        unit = Unit(grade=8, code="U1", title="Local Environment", order_no=1)
        db.add(unit)
        db.flush()

    for order, (code, title, skill, minutes, content, transcript) in enumerate(LESSON_SPECS, start=1):
        existing = db.execute(select(Lesson).where(Lesson.code == code)).scalar_one_or_none()
        if existing is not None:
            continue
        payload = {**content, "minutes": minutes}
        lesson = Lesson(unit_id=unit.id, code=code, title=title, skill=skill, order_no=order,
                        content=json.dumps(payload, ensure_ascii=False), transcript=transcript)
        db.add(lesson)
        db.flush()
        if code == "U1-L1":
            for i in range(1, 11):
                db.add(Question(lesson_id=lesson.id, qtype="mcq", skill="grammar", order_no=i,
                                prompt=f"Practice question {i}: My village ______ famous for its handicraft.",
                                options=json.dumps(["is", "are", "be", "been"]), correct_key="A",
                                explanation="Chủ ngữ số ít 'My village' → dùng 'is'."))
    db.commit()


def main() -> None:
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        ensure_users_and_classes(db)
        ensure_demo_unit(db)
        ensure_placement_content(db)
        print("Dữ liệu mẫu sẵn sàng:")
        print(f"  Quản trị : admin@truong.edu.vn / {SEED_PASSWORD}")
        print(f"  Giáo viên: gv.an@truong.edu.vn / {SEED_PASSWORD}")
        print("  Mã lớp   : 8A1X21 · 8A2X22 · 10A1X2")
        print("  Placement: 25 câu (10 ngữ pháp, 8 đọc, 7 nghe)")
    finally:
        db.close()


if __name__ == "__main__":
    main()
