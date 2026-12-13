"""Level 1 deadline alerts and the notification centre: /api/l1/notifications (office staff only)."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_principal, require_roles
from app.db.session import get_db
from app.schemas.l1_complaints import NotificationList, ReadBody
from app.services import l1_notification_service as service
from app.services.auth_service import Principal

router = APIRouter(prefix="/api/l1/notifications", tags=["l1"], dependencies=[Depends(require_roles("l1"))])


@router.get("", response_model=NotificationList)
def notifications(response: Response, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)) -> NotificationList:
    response.headers["Cache-Control"] = "no-store"
    return service.listing(db, user)


@router.post("/read", response_model=NotificationList)
def mark_read(body: ReadBody, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)) -> NotificationList:
    service.mark_read(db, user, body.keys)
    return service.listing(db, user)


@router.post("/read-all", response_model=NotificationList)
def mark_all_read(user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)) -> NotificationList:
    service.mark_read(db, user, None)
    return service.listing(db, user)
