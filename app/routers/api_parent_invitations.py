from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.routers.api_misc import role_only
from app.services import parent_invitations as invitations
from app.services.parent import REVOKE_STAFF_ONLY

router = APIRouter(prefix="/api/student/parent-invitations", tags=["parent-invitations"])


class ParentEmail(BaseModel):
    parent_email: str = Field(min_length=1, max_length=255)


@router.post("")
def issue(payload: ParentEmail, student: User = Depends(role_only("student")), db: Session = Depends(get_db)):
    code, error = invitations.issue(db, student, payload.parent_email)
    return JSONResponse({"detail": error} if error else {"code": code, "expires_in_hours": 24},
                        status_code=422 if error else 200, headers={"Cache-Control": "no-store"})


@router.post("/revoke", dependencies=[Depends(role_only("student"))])
def deny_student_revocation():
    raise HTTPException(status_code=403, detail=REVOKE_STAFF_ONLY)
