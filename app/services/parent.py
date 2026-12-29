"""Parent consent and current school authorization, shared by reports and the weekly job."""
from sqlalchemy import delete, func, literal, or_, select
from sqlalchemy.orm import Session as OrmSession, aliased
from app.models import Class, Enrollment, ParentLink, ParentInvitation, User
from app.services.security import has_role


def role_sql(model, role):
    extras = literal(",") + func.replace(func.lower(func.coalesce(model.extra_roles, "")), " ", "") + literal(",")
    return or_(model.role == role, extras.like("%,"+role+",%"))


def current_school(link=ParentLink, require_approver=True):
    """Current active roster and both accounts. SQL predicate can also guard notifications."""
    p, s, t = aliased(User), aliased(User), aliased(User)
    school = select(Enrollment.id).join(Class, Class.id == Enrollment.class_id).join(
        t, t.id == Class.teacher_id).where(Enrollment.student_id == link.student_id,
        Enrollment.status == "active", t.is_active.is_(True), role_sql(t, "teacher"))
    if require_approver:
        school = school.where(or_(
            Class.teacher_id == link.approved_by,
            link.legacy_approved.is_(True) & link.approved_by.is_(None),
        ))
    return (select(p.id).where(p.id==link.parent_id,p.is_active.is_(True),role_sql(p,"parent")).correlate(link).exists()
            & select(s.id).where(s.id==link.student_id,s.is_active.is_(True),role_sql(s,"student")).correlate(link).exists()
            & school.correlate(link).exists())


def valid_approval(link=ParentLink):
    authorized = or_(link.student_authorized_at.is_not(None), link.legacy_approved.is_(True))
    return (link.status == "approved") & authorized & current_school(link)


def request_link(db: OrmSession, parent: User, invite_code: str):
    from app.services.parent_invitations import redeem
    return redeem(db,parent,invite_code)


def approved_student_ids(db, parent):
    return list(db.scalars(select(ParentLink.student_id).where(
        ParentLink.parent_id == parent.id, valid_approval()).distinct()))


def visible_links(db,parent):
    return list(db.scalars(select(ParentLink).where(ParentLink.parent_id==parent.id,
        or_(
            (ParentLink.status == "pending") & ParentLink.student_authorized_at.is_not(None)
            & current_school(require_approver=False),
            valid_approval(),
        ))))


def children(db,parent):
    ids=approved_student_ids(db,parent)
    return list(db.scalars(select(User).where(User.id.in_(ids)))) if ids else []


def pending_for_teacher(db, teacher):
    rows=db.execute(select(ParentLink, User, Class).join(User,User.id==ParentLink.student_id)
        .join(Enrollment,Enrollment.student_id==User.id).join(Class,Class.id==Enrollment.class_id)
        .where(ParentLink.status=="pending",ParentLink.student_authorized_at.is_not(None),
               Class.teacher_id==teacher.id,Enrollment.status=="active",current_school(require_approver=False))).all()
    return [{"link":link,"student":student,"parent":db.get(User,link.parent_id),"klass":klass}
            for link,student,klass in rows]


def decide(db,teacher,link_id,approve):
    from app.services.ownership import student_of_teacher
    from app.services import notify,audit
    link=db.scalar(select(ParentLink).where(ParentLink.id==link_id,ParentLink.status=="pending",
        ParentLink.student_authorized_at.is_not(None),current_school(require_approver=False)))
    if link is None or type(approve) is not bool or not student_of_teacher(db,teacher,link.student_id):
        return False,"Không tìm thấy yêu cầu liên kết thuộc lớp đang phụ trách."
    link.status="approved" if approve else "rejected"
    link.approved_by=teacher.id
    notify.push(db,link.parent_id,"Liên kết với con đã được duyệt" if approve else "Yêu cầu liên kết bị từ chối",
                "Bạn có thể xem báo cáo của con." if approve else "Hãy yêu cầu học sinh cấp mã mới.")
    audit.log(db,teacher,"parent_approve" if approve else "parent_reject",f"parent_link:{link.id}",
              f"phụ huynh {link.parent_id} → học sinh {link.student_id}")
    db.commit()
    return True,None


def can_view(db,parent,student_id):
    return student_id in approved_student_ids(db,parent)


def unlink(db,parent,student_id):
    db.execute(delete(ParentInvitation).where(ParentInvitation.parent_id==parent.id,ParentInvitation.student_id==student_id))
    result=db.execute(delete(ParentLink).where(ParentLink.parent_id==parent.id,ParentLink.student_id==student_id))
    db.commit()
    return bool(result.rowcount)
