from datetime import UTC, datetime

from db.models import Notification, User
from dependencies import DB, CurrentUser
from fastapi import APIRouter, HTTPException
from services import notifications as svc
from sqlalchemy import func, select, update

from api.schemas import (
    NotificationListOut,
    NotificationOut,
    NotificationSettingsIn,
    NotificationSettingsOut,
)

router = APIRouter(tags=["notifications"])


@router.get("/notifications", response_model=NotificationListOut)
async def list_notifications(
    user: CurrentUser, db: DB, unread: bool | None = None
) -> NotificationListOut:
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread is True:
        stmt = stmt.where(Notification.read_at.is_(None))
    elif unread is False:
        stmt = stmt.where(Notification.read_at.is_not(None))
    rows = (
        (await db.execute(stmt.order_by(Notification.created_at.desc()).limit(50))).scalars().all()
    )
    count = await db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
    )
    return NotificationListOut(
        items=[NotificationOut.model_validate(r) for r in rows], unread_count=count or 0
    )


@router.post("/notifications/read-all", status_code=204)
async def read_all(user: CurrentUser, db: DB) -> None:
    await db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await db.commit()


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
async def mark_read(notification_id: str, user: CurrentUser, db: DB) -> Notification:
    row = await db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(row)
    return row


async def _settings_out(user: CurrentUser, db: DB) -> NotificationSettingsOut:
    row = await db.get(User, user.id)
    return NotificationSettingsOut(
        notify_email=row.notify_email if row else None,
        account_email=user.email,
        email_notifications=(row.email_notifications if row else None) or "long",
        email_configured=svc.email_configured(),
    )


@router.get("/me/notification-settings", response_model=NotificationSettingsOut)
async def get_notification_settings(user: CurrentUser, db: DB) -> NotificationSettingsOut:
    return await _settings_out(user, db)


@router.put("/me/notification-settings", response_model=NotificationSettingsOut)
async def put_notification_settings(
    body: NotificationSettingsIn, user: CurrentUser, db: DB
) -> NotificationSettingsOut:
    row = await db.get(User, user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="User not found")
    address = (body.notify_email or "").strip() or None
    if address and ("@" not in address or " " in address):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    row.notify_email = address
    row.email_notifications = body.email_notifications
    await db.commit()
    return await _settings_out(user, db)


@router.post("/me/notification-settings/test")
async def send_test_email(user: CurrentUser, db: DB) -> dict[str, str]:
    if not svc.email_configured():
        raise HTTPException(status_code=409, detail="Email isn't set up on this server yet.")
    row = await db.get(User, user.id)
    to = (row.notify_email or row.email) if row else None
    if not to:
        raise HTTPException(status_code=409, detail="Add an email address first.")
    title = "LitPrism test email"
    text, page = svc.render_email(title, "Email notifications are working.", "/")
    try:
        await svc.send_email_message(to, title, text, page)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=502, detail="The email service did not accept the message."
        ) from exc
    return {"message": f"Test email sent to {to}"}
