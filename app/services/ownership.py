"""Shared current assignment and student ownership predicates."""
from sqlalchemy import and_, select
from app.models import Assignment, Class, Enrollment, Submission, User
from app.services.security import has_role

def active_pair():
    return and_(Enrollment.student_id == Submission.student_id,
                Enrollment.class_id == Assignment.class_id, Enrollment.status == "active")

def student_of_teacher(db, teacher, student_id):
    return teacher.is_active and has_role(teacher,"teacher") and db.scalar(
        select(Enrollment.id).join(Class,Class.id==Enrollment.class_id).where(
            Enrollment.student_id==student_id, Enrollment.status=="active", Class.teacher_id==teacher.id).limit(1)) is not None

def owns_submission(db,teacher,sub,kinds=None):
    if not teacher.is_active or not has_role(teacher,"teacher"): return False
    stmt=select(Submission.id).join(Assignment,Assignment.id==Submission.assignment_id).join(
        Class,Class.id==Assignment.class_id).join(Enrollment,active_pair()).where(
        Submission.id==sub.id,Class.teacher_id==teacher.id)
    if kinds: stmt=stmt.where(Assignment.kind.in_(kinds))
    return db.scalar(stmt.limit(1)) is not None
