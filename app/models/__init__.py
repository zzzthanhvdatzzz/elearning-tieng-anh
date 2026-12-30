"""Import toàn bộ model cho create_all và Alembic."""
from app.models.content import Lesson, Question, Unit
from app.models.family import FamilyContact, MonthlyReportDelivery, TeacherMonthlyNote
from app.models.school import Class, Enrollment, ParentInvitation, ParentLink
from app.models.tracking import (AuditLog, Badge, DailyStudyTime, Notification, Progress, SectionStudyTime, StudentBadge, StudyEvent,
                                 VideoProgress, WeeklyReportDelivery)
from app.models.user import LoginHistory, Session, User
from app.models.work import Answer, Assignment, AssignmentRecipient, AssignmentQuestion, RubricScore, Submission

__all__ = [
    "User", "Session", "LoginHistory",
    "Class", "Enrollment", "ParentLink", "ParentInvitation",
    "FamilyContact", "MonthlyReportDelivery", "TeacherMonthlyNote",
    "Unit", "Lesson", "Question",
    "Assignment", "AssignmentRecipient", "AssignmentQuestion", "Submission", "Answer", "RubricScore",
    "Progress", "SectionStudyTime", "StudyEvent", "Badge", "StudentBadge", "Notification", "AuditLog", "VideoProgress",
    "DailyStudyTime", "WeeklyReportDelivery",
]
