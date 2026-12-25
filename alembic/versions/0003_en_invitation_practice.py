"""Translate the stock Grade 8 invitations practice prompts."""

import json

import sqlalchemy as sa
from alembic import op

revision = "0003_en_invitation_practice"
down_revision = "0002_weekly_reporting"
branch_labels = None
depends_on = None

PROMPTS = (
    (1,
     '[Audio] Trong hội thoại 1 (Track 4), Trang mời Ann làm gì vào Chủ nhật?',
     '[Audio] In dialogue 1 (Track 4), what does Trang invite Ann to do on Sunday?'),
    (2,
     "[Audio] Trong hội thoại 2 (Track 4), Mark đáp lại lời rủ 'Do you fancy going for a walk?' như thế nào?",
     "[Audio] In dialogue 2 (Track 4), how does Mark reply to 'Do you fancy going for a walk?'"),
    (3,
     'Câu mời nào sau đây đúng ngữ pháp?',
     'Which invitation is grammatically correct?'),
    (4,
     "Khi bạn bè mời 'Would you like to try my home-made pizza?', câu nhận lời lịch sự nhất là:",
     "A friend asks, 'Would you like to try my home-made pizza?' Which is the most polite way to accept?"),
    (5,
     'Theo bài đọc, Sakura đến từ đâu và thích hoạt động nào?',
     'In the reading passage, where is Sakura from and what activity does she enjoy?'),
    (6,
     'Sakura làm origami cùng với ai?',
     'Who does Sakura do origami with?'),
    (7,
     'Eric thường đi trượt ván tuyết (snowboarding) cùng ai và vào lúc nào?',
     'Who does Eric usually go snowboarding with, and when?'),
    (8,
     'Theo Eric, môn snowboarding mang lại lợi ích gì?',
     'According to Eric, what are the benefits of snowboarding?'),
    (9,
     'Lan chơi cầu lông gần như mỗi buổi chiều cùng với ai?',
     'Who does Lan play badminton with almost every afternoon?'),
    (10,
     'Ngoài việc là môn thể thao dễ chơi, cầu lông giúp Lan điều gì?',
     'Besides being easy to play, how does badminton help Lan?'),
)


def _translate(reverse: bool) -> None:
    units = sa.table("units", sa.column("id"), sa.column("grade"), sa.column("code"))
    lessons = sa.table("lessons", sa.column("id"), sa.column("unit_id"), sa.column("code"))
    questions = sa.table("questions", sa.column("lesson_id"), sa.column("order_no"),
                         sa.column("prompt"), sa.column("options"))
    lesson_ids = sa.select(lessons.c.id).join(units, lessons.c.unit_id == units.c.id).where(
        units.c.grade == 8, units.c.code == "U1", lessons.c.code == "U1-L4",
    )
    db = op.get_bind()
    for order, vietnamese, english in PROMPTS:
        old, new = (english, vietnamese) if reverse else (vietnamese, english)
        values = {"prompt": new}
        if order == 6:
            old_option, new_option = "On her own (một mình)", "On her own"
            if reverse:
                old_option, new_option = new_option, old_option
            values["options"] = sa.func.replace(
                questions.c.options,
                json.dumps(old_option, ensure_ascii=False),
                json.dumps(new_option, ensure_ascii=False),
            )
        db.execute(questions.update().where(
            questions.c.lesson_id.in_(lesson_ids),
            questions.c.order_no == order,
            questions.c.prompt == old,
        ).values(values))


def upgrade() -> None:
    _translate(reverse=False)


def downgrade() -> None:
    _translate(reverse=True)
