"""Check a synthetic historical SQLite database, then the actual Alembic upgrade. No live DB."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

def main():
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp, "fixture.sqlite")
        env = {**os.environ, "DATABASE_URL": "sqlite:///" + path.as_posix(), "PYTHONUTF8": "1"}
        def upgrade(rev): subprocess.run([sys.executable, "-m", "alembic", "upgrade", rev], env=env, check=True)
        upgrade("0004_practice_content")
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("INSERT INTO users(email,password_hash,full_name,role) VALUES('s@example.invalid','fixture','Synthetic S','student')")
            db.execute("INSERT INTO users(email,password_hash,full_name,role) VALUES('p@example.invalid','fixture','Synthetic P','parent')")
            db.executemany(
                "INSERT INTO parent_links(parent_id,student_id,status) VALUES(2,1,?)",
                [("approved",), ("pending",), ("rejected",)],
            )
            db.execute("INSERT INTO users(email,password_hash,full_name,role) VALUES('t@example.invalid','fixture','Synthetic T','teacher')")
            db.execute("INSERT INTO classes(name,grade,join_code,teacher_id) VALUES('Fixture A',8,'FIX001',3),('Fixture B',8,'FIX002',3)")
            db.execute("INSERT INTO enrollments(class_id,student_id,status) VALUES(1,1,'active'),(2,1,'active')")
            db.execute("INSERT INTO units(code,grade,title) VALUES('AUD1',8,'Historical unit')")
            db.execute("INSERT INTO lessons(unit_id,code,title,skill) VALUES(1,'AUD1-L1','Fixture lesson','vocab')")
            db.executemany(
                """INSERT INTO assignments(class_id,teacher_id,lesson_id,title,kind,max_attempts,weight_auto,weight_teacher)
                   VALUES(?,3,1,?,?,?,?,?)""",
                [
                    (1, "Luyện tập — Fixture lesson", "practice", 3, 1, 0),
                    (2, "Luyện tập — Fixture lesson", "practice", 3, 1, 0),
                    (1, "Bài viết — Fixture lesson", "writing", 2, 0, 1),
                    (1, "Bài nói — Fixture lesson", "speaking", 2, 0, 1),
                    (1, "Teacher-created quiz", "practice", 3, 1, 0),
                ],
            )
            db.execute("UPDATE assignments SET created_at=datetime('now','-1 day') WHERE id=1")
            db.execute("INSERT INTO notifications(user_id,title,body) VALUES(1,'Bài mới: Luyện tập — Fixture lesson','Hạn nộp: không có hạn.')")
            db.execute("INSERT INTO submissions(assignment_id,student_id,attempt_no,final_score) VALUES(1,1,1,8.5)")

        upgrade("head"); upgrade("head")
        with closing(sqlite3.connect(path)) as db:
            links = db.execute("SELECT status, student_authorized_at, legacy_approved FROM parent_links ORDER BY id").fetchall()
            assert links == [("approved", None, 1), ("legacy_hold", None, 0), ("rejected", None, 0)], links
            sources = db.execute("SELECT source FROM assignments ORDER BY id").fetchall()
            assert sources == [("self",), ("legacy",), ("self",), ("self",), ("legacy",)], sources
            assert db.execute("SELECT assignment_id, final_score FROM submissions").fetchone() == (1, 8.5)
            assert db.execute("SELECT status FROM enrollments ORDER BY id").fetchall()==[("review",),("review",)]
            assert db.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='uq_active_student_enrollment'").fetchone()
            for t in (
                "parent_invitations", "section_study_time", "login_history", "study_events",
                "family_contacts", "monthly_report_deliveries", "teacher_monthly_notes",
            ):
                assert db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone(), t
            sub_cols = {r[1] for r in db.execute("PRAGMA table_info(submissions)")}
            assert {"practice_materials", "credited_from_id"}.issubset(sub_cols), sub_cols
            q_cols = {r[1] for r in db.execute("PRAGMA table_info(questions)")}
            assert {"answer_payload", "source_key", "review_status"}.issubset(q_cols), q_cols
            head = db.execute("SELECT version_num FROM alembic_version").fetchone()[0]
            assert head == "0012_practice_credit", head
            print("Historical approvals, self-practice and scores verified. Alembic head:", head, "; idempotent second upgrade.")
        mid = Path(temp, "from_0010.sqlite"); env["DATABASE_URL"] = "sqlite:///" + mid.as_posix()
        upgrade("0010_teacher_questions"); upgrade("head")
        with closing(sqlite3.connect(mid)) as db:
            assert db.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0012_practice_credit"
        print("Upgrade 0010_teacher_questions -> head: OK")
        other = Path(temp, "clean.sqlite"); env["DATABASE_URL"] = "sqlite:///" + other.as_posix()
        upgrade("head"); print("Fresh SQLite to head: OK")
if __name__ == "__main__":
    main()
