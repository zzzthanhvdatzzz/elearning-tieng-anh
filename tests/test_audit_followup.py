from datetime import datetime, timedelta
from sqlalchemy import select
from app.models import Assignment, Class, Enrollment, Lesson, ParentLink, Submission, Unit, User, Progress, LoginHistory
from app.services import placement, report, parent, grading, storage
from app.services.security import hash_password
from tests.conftest import client_for, PASSWORD
from app.seed import ensure_demo_unit

H={"X-Requested-With":"fetch"}

def test_transferred_student_separates_queues_reports_and_parent(db, student, teacher_and_class, other_teacher, teacher_client, student_client, monkeypatch, tmp_path):
    monkeypatch.delenv("AWS_ENDPOINT_URL_S3", raising=False)
    monkeypatch.setattr(storage, "BASE_DIR", tmp_path)
    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path / "data/uploads/speaking")
    old=db.scalar(select(Class).where(Class.join_code=="TEST01"))
    new=Class(name="Fixture new",grade=10,join_code="NEW123",teacher_id=other_teacher.id)
    db.add(new); db.flush()
    par=User(email="audit-parent@example.invalid",password_hash=hash_password(PASSWORD),full_name="Fixture",role="parent")
    db.add(par); db.flush()
    link=ParentLink(parent_id=par.id,student_id=student.id,status="pending",student_authorized_at=datetime.utcnow())
    db.add(link)
    audio_rel, _ = storage.save_audio(student.id, 1, "fixture.webm", b"fixture-audio")
    subs={}
    for kind in ("writing","speaking","placement"):
        a=Assignment(class_id=old.id,teacher_id=teacher_and_class.id,kind=kind,title=kind,
                     placement_term=placement.configured_term() if kind=="placement" else None)
        db.add(a);db.flush()
        q=Submission(assignment_id=a.id,student_id=student.id,status="awaiting_teacher",
                     text_content="Fixture text", audio_path=audio_rel if kind=="speaking" else None)
        db.add(q);db.flush();subs[kind]=q.id
    db.commit()
    p=client_for(par.email); assert teacher_client.post(f"/api/teacher/parent-requests/{link.id}",headers=H,json={"approve":"false"}).status_code==422
    assert teacher_client.post(f"/api/teacher/parent-requests/{link.id}",headers=H,json={"approve":True}).status_code==200
    assert p.get(f"/api/parent/report/{student.id}").status_code==200
    assert [x["id"] for x in teacher_client.get("/api/teacher/submissions").json()["items"]]==[subs["writing"]]
    assert [x["id"] for x in teacher_client.get("/api/teacher/placement").json()["items"]]==[subs["placement"]]
    assert [x["id"] for x in teacher_client.get("/api/teacher/speaking").json()["items"]]==[subs["speaking"]]
    assert teacher_client.get(f"/api/teacher/submissions/{subs['placement']}").status_code in (403,404)
    assert teacher_client.get(f"/teacher/placement/{subs['writing']}").status_code in (403,404)
    from app.services.classes import remove_student,add_student_by_email
    # V3 Ca 10: không cho chuyển lớp khi còn bài chờ chấm
    assert not remove_student(db,old,student.id)
    for sid in subs.values():
        db.get(Submission, sid).status = "graded"
    db.commit()
    assert remove_student(db,old,student.id)
    assert add_student_by_email(db,new,student.email)[1] is None
    assert teacher_client.get(f"/api/reports/student/{student.id}").status_code==403
    assert not teacher_client.get("/api/teacher/submissions").json()["items"]
    assert not teacher_client.get("/api/teacher/speaking").json()["items"]
    assert not teacher_client.get("/api/teacher/placement").json()["items"]
    assert p.get(f"/api/parent/report/{student.id}").status_code==403
    assert not p.get("/api/dashboard").json()["children"][0].get("minutes") if p.get("/api/dashboard").json()["children"] else True
    visible=client_for(other_teacher.email).get(f"/api/reports/student/{student.id}")
    assert visible.status_code==200 and visible.json()["recent"]==[]

def test_old_term_and_missing_parts_never_change_current_cefr(db,student,teacher_and_class,monkeypatch):
    k=placement.active_class(db,student.id)
    monkeypatch.setenv("SCHOOL_TERM","OLD")
    old=placement.ensure_placement_assignment(db,k)
    sub=Submission(assignment_id=old.id,student_id=student.id,status="awaiting_teacher",auto_score=10,text_content="Fixture")
    db.add(sub);student.cefr_level="A2";db.commit()
    monkeypatch.setenv("SCHOOL_TERM","NEW")
    rubric={x:2.5 for x in placement.RUBRIC_CRITERIA}
    assert placement.grade_placement(db,sub,rubric,teacher_and_class)[1]
    assert not placement.reopen_placement(db,sub,teacher_and_class,"A synthetic reopen reason")[0]
    assert student.cefr_level=="A2"
    qs=placement.placement_questions(db);q=next(x for x in qs if x.skill=="grammar")
    parts=placement.part_scores([{"question_id":q.id,"is_correct":True}],qs)
    assert parts["grammar"]==1.0 and parts["reading"]==parts["listening"]==0
    assert placement.submit_placement(db,student,{q.id:"A"}," ")[1]

def test_progress_event_id_and_login_history(db,student,student_client):
    ensure_demo_unit(db); lid=db.scalar(select(Lesson.id).join(Unit).where(Unit.grade==8))
    path=f"/api/lessons/{lid}/progress"
    data={"event_id":"evt_test_audit_0001","sections":{"reading":12},"completed":True}
    assert student_client.post(path,headers=H,json=data).status_code==200
    assert student_client.post(path,headers=H,json=data).json()["seconds"]==12
    db.expire_all()
    r=report.class_report(db,placement.active_class(db,student.id));assert r["lesson_completion"][0]["done"]==1
    client_for(student.email)
    assert len(list(db.scalars(select(LoginHistory).where(LoginHistory.user_id==student.id))))>=2

def test_review_snapshot_and_audio_failure(db,student,student_client,monkeypatch):
    ensure_demo_unit(db);lesson=db.scalar(select(Lesson).join(Unit).where(Unit.grade==8,Lesson.code=="U1-L1"))
    q=lesson.questions[0];old=q.prompt
    from app.services import practice,speaking
    s,err=practice.submit_practice(db,student,lesson.id,{q.id:q.correct_key});assert err is None
    q.prompt="Updated question";db.commit()
    assert practice.submission_review(db,s)[0]["question"].prompt==old
    s.audio_path="speaking/fake.mp3";s.submitted_at=datetime.utcnow()-timedelta(days=200);db.commit()
    monkeypatch.setattr(storage,"delete_audio_file",lambda p:False)
    assert speaking.delete_student_audio(db,student,s.id)[0]==False
    assert storage.purge_old_audio(db)["failed"]==1 and s.audio_path

def test_question_skills_login_retention_and_legacy_duplicate_unlink(db, student, teacher_and_class):
    from app.services import practice
    from app.services.security import recent_logins, purge_login_history
    ensure_demo_unit(db)
    lesson=db.scalar(select(Lesson).join(Unit).where(Unit.grade==8,Lesson.code=="U1-L1"))
    q1,q2=lesson.questions[:2];q1.skill="grammar";q2.skill="reading";db.commit()
    result,error=practice.submit_practice(db,student,lesson.id,{q1.id:q1.correct_key,q2.id:""})
    assert error is None
    rows={r["skill"]:r for r in report.skill_rows(db,student.id)}
    assert "grammar" in rows and rows["reading"]["avg"]==0
    db.add(LoginHistory(user_id=student.id,at=datetime.utcnow()-timedelta(days=91)))
    db.add(LoginHistory(user_id=student.id,at=datetime.utcnow()));db.commit()
    assert len(recent_logins(db,student.id))==1
    purge_login_history(db);db.commit()
    assert len(list(db.scalars(select(LoginHistory).where(LoginHistory.user_id==student.id))))==1
    p=User(email="p-old@example.invalid",role="parent",password_hash="fixture")
    db.add(p);db.flush()
    db.add_all([ParentLink(parent_id=p.id,student_id=student.id,status="legacy_hold") for _ in range(2)])
    db.commit()
    link_id = db.scalar(select(ParentLink.id).where(ParentLink.parent_id == p.id))
    assert parent.revoke(db, teacher_and_class, link_id)
    assert not list(db.scalars(select(ParentLink).where(ParentLink.parent_id==p.id)))
