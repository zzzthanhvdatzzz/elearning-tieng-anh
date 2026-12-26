"""US15: exercise the shipped template via the actual HTTP import handler."""
from io import BytesIO
from pathlib import Path
from time import perf_counter
from openpyxl import load_workbook
from sqlalchemy import func, select
from app.models import Question
from tests.conftest import csrf_of
from tests.test_admin import _lesson, admin_client, admin_user  # noqa: F401


def test_ten_column_template_and_240_question_batch(admin_client, db):
    lesson = _lesson(db)
    template = Path(__file__).resolve().parents[1] / "data/templates/mau_cau_hoi.xlsx"
    book = load_workbook(template)
    ws = book.worksheets[0]
    assert [c.value for c in ws[1]][-2:] == ["lesson_code", "qtype"] and ws.max_column == 10
    ws.delete_rows(2, ws.max_row)
    for i in range(240):
        ws.append(["grammar", f"QA fixture {i}", "a", "b", "c", "d", "A", "", lesson.code, "mcq"])
    ws.append(["grammar", "wrong lesson", "a", "b", "c", "d", "A", "", "wrong-lesson", "mcq"])
    ws.append(["grammar", "wrong type", "a", "b", "c", "d", "A", "", lesson.code, "essay"])
    buf = BytesIO(); book.save(buf); book.close()
    before = db.scalar(select(func.count()).select_from(Question).where(Question.lesson_id == lesson.id))
    token = csrf_of(admin_client); start = perf_counter()
    res = admin_client.post("/admin/questions/import", data={"lesson_id": str(lesson.id), "_csrf": token},
        files={"file": ("fixture.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        follow_redirects=True)
    elapsed = perf_counter() - start
    assert res.status_code == 200, res.text[:150]
    assert db.scalar(select(func.count()).select_from(Question).where(Question.lesson_id == lesson.id)) == before + 240
    assert "242" in res.text and "243" in res.text and elapsed < 30
    print(f"US15 HTTP import: 240 valid, 2 rejected, {elapsed:.3f}s")
