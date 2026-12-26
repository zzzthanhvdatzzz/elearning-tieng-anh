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
            db.execute("INSERT INTO parent_links(parent_id,student_id,status) VALUES(2,1,'approved')")
            db.execute("INSERT INTO users(email,password_hash,full_name,role) VALUES('t@example.invalid','fixture','Synthetic T','teacher')")
            db.execute("INSERT INTO classes(name,grade,join_code,teacher_id) VALUES('Fixture A',8,'FIX001',3),('Fixture B',8,'FIX002',3)")
            db.execute("INSERT INTO enrollments(class_id,student_id,status) VALUES(1,1,'active'),(2,1,'active')")
        upgrade("head"); upgrade("head")
        with closing(sqlite3.connect(path)) as db:
            link = db.execute("SELECT status,student_authorized_at FROM parent_links").fetchone()
            assert link == ("legacy_hold", None), link
            assert db.execute("SELECT status FROM enrollments ORDER BY id").fetchall()==[("review",),("review",)]
            assert db.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='uq_active_student_enrollment'").fetchone()
            for t in ("parent_invitations", "section_study_time","login_history","study_events"):
                assert db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()
            print("Legacy synthetic pair preserved, held without consent. Alembic head:", db.execute(
                "SELECT version_num FROM alembic_version").fetchone()[0], "; idempotent second upgrade.")
        other = Path(temp, "clean.sqlite"); env["DATABASE_URL"] = "sqlite:///" + other.as_posix()
        upgrade("head"); print("Fresh SQLite to head: OK")
if __name__ == "__main__":
    main()
