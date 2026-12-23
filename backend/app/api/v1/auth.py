import logging
import secrets
import uuid
from datetime import UTC

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import (
    auth_rate_limit,
    change_password_rate_limit,
    clear_rate_limit,
    get_current_user,
    rate_limit_count,
    record_rate_limit_hit,
    refresh_rate_limit,
    sensitive_auth_rate_limit,
)
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.db.session import get_db
from app.models.entities import RefreshToken, Role, User
from app.schemas.common import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    SessionOut,
    TokenActionIn,
    TokenOut,
    UserOut,
)
from app.services import core as svc
from app.services.email import get_email_service

logger = logging.getLogger("skillbridge.auth")
router = APIRouter(prefix="/auth", tags=["auth"])
REFRESH_COOKIE = "skillbridge_refresh"
CSRF_COOKIE = "skillbridge_csrf"


def _deliver_email(user_id, email: str, kind: str, raw_token: str) -> None:
    """Background email delivery. Runs after the response is sent so a slow
    or failing SMTP server can never block registration/login (observed
    60-90s auth hangs/502s with synchronous SMTP). Failure is audited and
    recorded for admin monitoring; the account is never silently verified.
    """
    try:
        service = get_email_service()
        if kind == "verify_email":
            service.send_verification_email(to=email, token=raw_token)
        else:
            service.send_password_reset_email(to=email, token=raw_token)
    except Exception:
        logger.warning("background %s email delivery failed", kind)
        try:
            from app.db.session import SessionLocal

            db = SessionLocal()
            try:
                svc.audit(db, user_id, "email.failed", str(user_id), kind=kind)
                db.commit()
            finally:
                db.close()
        except Exception:
            logger.warning("could not audit email failure (%s)", kind)


def _queue_email(background: BackgroundTasks, user: User, kind: str, raw_token: str) -> None:
    background.add_task(_deliver_email, user.id, user.email, kind, raw_token)


def _set_csrf_cookie(response: Response) -> None:
    settings = get_settings()
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(32),
        httponly=False,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
        max_age=settings.refresh_token_days * 24 * 3600,
    )


def csrf_protect(request: Request) -> None:
    """CSRF defence for cookie-authenticated endpoints (refresh/logout).

    Browsers always send Origin on POST: when present it must be an allowed
    origin, and the double-submit token (cookie vs X-CSRF-Token header) must
    match. Non-browser clients without Origin use body tokens / bearer auth
    and are not cookie-ambient, so they are unaffected.
    """
    origin = request.headers.get("origin")
    if not origin:
        return
    settings = get_settings()
    allowed = set(settings.cors_origin_list) | {settings.frontend_url.rstrip("/")}
    if origin.rstrip("/") not in allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cross-site request blocked")
    cookie_token = request.cookies.get(CSRF_COOKIE)
    header_token = request.headers.get("x-csrf-token")
    if cookie_token and not (header_token and secrets.compare_digest(cookie_token, header_token)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token missing or invalid")


def _set_refresh_cookie(response: Response, raw: str) -> None:
    settings = get_settings()
    response.set_cookie(
        REFRESH_COOKIE,
        raw,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/api/v1/auth",
        max_age=settings.refresh_token_days * 24 * 3600,
    )


def _token_response(response: Response, db: Session, user: User, dev_token: str | None = None) -> TokenOut:
    raw_refresh = svc.issue_refresh_token(db, user)
    db.commit()
    db.refresh(user)
    _set_refresh_cookie(response, raw_refresh)
    _set_csrf_cookie(response)
    return TokenOut(
        access_token=create_access_token(user.id, user.role.value),
        user=UserOut.model_validate(user),
        dev_verification_token=dev_token,
    )


@router.post(
    "/register",
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(auth_rate_limit)],
)
def register(
    payload: RegisterIn, response: Response, background: BackgroundTasks, db: Session = Depends(get_db)
):
    """Public registration always creates a student (no self-service staff)."""
    user = svc.create_user(
        db, email=payload.email, password=payload.password, full_name=payload.full_name, role=Role.student
    )
    if payload.institution_code:
        institution = svc.find_institution_by_join_code(db, payload.institution_code)
        if not institution:
            db.rollback()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown institution join code")
        svc.join_institution(db, user, institution)
    elif payload.institution_id:
        from app.models.entities import Institution

        institution = db.get(Institution, payload.institution_id)
        if not institution or not institution.is_active or institution.directory_status != "approved":
            db.rollback()
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown college")
        svc.join_institution(db, user, institution, affiliation_status="selected")
    verification = svc.issue_auth_token(db, user, "verify_email", hours=48)
    db.flush()
    _queue_email(background, user, "verify_email", verification)
    svc.audit(db, user.id, "auth.register", str(user.id))
    dev = verification if get_settings().dev_tokens_enabled else None
    return _token_response(response, db, user, dev_token=dev)


@router.post("/login", response_model=TokenOut, dependencies=[Depends(auth_rate_limit)])
def login(payload: LoginIn, response: Response, db: Session = Depends(get_db)):
    # Per-account failed-login throttle (in addition to the per-IP limit):
    # distributed credential stuffing against one account is capped, and a
    # successful login clears the counter. Email is hashed in the key.
    import hashlib

    account_key = "login-failed:" + hashlib.sha256(payload.email.strip().lower().encode()).hexdigest()[:32]
    if rate_limit_count(account_key) >= get_settings().login_failed_rate_limit_per_minute:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed login attempts for this account; please wait a minute",
        )
    try:
        user = svc.authenticate(db, payload.email, payload.password)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            record_rate_limit_hit(account_key)
        raise
    clear_rate_limit(account_key)
    svc.audit(db, user.id, "auth.login", str(user.id))
    return _token_response(response, db, user)


@router.post(
    "/refresh",
    response_model=TokenOut,
    dependencies=[Depends(csrf_protect), Depends(refresh_rate_limit)],
)
def refresh(
    response: Response,
    payload: RefreshIn | None = None,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    db: Session = Depends(get_db),
):
    raw = (payload.refresh_token if payload else None) or refresh_cookie
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token required")
    user, new_raw = svc.rotate_refresh_token(db, raw)
    if user.must_change_password:
        # Allowlist is me/change-password/logout only; a fresh login is
        # required to reach change-password after the access token expires.
        svc.revoke_all_refresh_tokens(db, user.id)
        db.commit()
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            {
                "code": "must_change_password",
                "message": "You must change your temporary password before continuing",
            },
        )
    db.commit()
    _set_refresh_cookie(response, new_raw)
    _set_csrf_cookie(response)
    return TokenOut(
        access_token=create_access_token(user.id, user.role.value), user=UserOut.model_validate(user)
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(csrf_protect)])
def logout(
    response: Response,
    payload: RefreshIn | None = None,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    db: Session = Depends(get_db),
):
    raw = (payload.refresh_token if payload else None) or refresh_cookie
    svc.revoke_refresh_token(db, raw)
    db.commit()
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/verify-email", dependencies=[Depends(sensitive_auth_rate_limit)])
def verify_email(payload: TokenActionIn, db: Session = Depends(get_db)):
    user = svc.consume_auth_token(db, payload.token, "verify_email")
    user.is_email_verified = True
    svc.audit(db, user.id, "auth.verify_email", str(user.id))
    db.commit()
    return {"detail": "Email verified"}


@router.post(
    "/forgot-password", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(auth_rate_limit)]
)
def forgot_password(payload: ForgotPasswordIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    user = svc.get_user_by_email(db, payload.email)
    dev_token = None
    if user and user.is_active:
        raw = svc.issue_auth_token(db, user, "reset_password", hours=2)
        _queue_email(background, user, "reset_password", raw)
        svc.audit(db, user.id, "auth.forgot_password", str(user.id))
        db.commit()
        dev_token = raw if get_settings().dev_tokens_enabled else None
    # Identical response whether or not the account exists.
    body = {"detail": "If an account exists for that email, a reset link has been sent"}
    if dev_token:
        body["dev_reset_token"] = dev_token
    return body


@router.post("/reset-password", dependencies=[Depends(sensitive_auth_rate_limit)])
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    user = svc.consume_auth_token(db, payload.token, "reset_password")
    problem = validate_password_strength(payload.new_password, email=user.email, full_name=user.full_name)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    svc.revoke_all_refresh_tokens(db, user.id)
    svc.audit(db, user.id, "auth.reset_password", str(user.id))
    db.commit()
    return {"detail": "Password updated; please log in again"}


@router.post("/change-password", dependencies=[Depends(change_password_rate_limit)])
def change_password(
    payload: ChangePasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "New password must differ from the current password"
        )
    problem = validate_password_strength(payload.new_password, email=user.email, full_name=user.full_name)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    svc.revoke_all_refresh_tokens(db, user.id)
    svc.audit(db, user.id, "auth.change_password", str(user.id))
    db.commit()
    return {"detail": "Password updated; please log in again"}


@router.post(
    "/resend-verification", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(auth_rate_limit)]
)
def resend_verification(
    background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if user.is_email_verified:
        return {"detail": "Your email is already verified"}
    raw = svc.issue_auth_token(db, user, "verify_email", hours=48)
    _queue_email(background, user, "verify_email", raw)
    svc.audit(db, user.id, "auth.resend_verification", str(user.id))
    db.commit()
    body = {"detail": "A new verification link is being sent"}
    if get_settings().dev_tokens_enabled:
        body["dev_verification_token"] = raw
    return body


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    user: User = Depends(get_current_user),
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    db: Session = Depends(get_db),
):
    current_hash = hash_token(refresh_cookie) if refresh_cookie else None
    rows = db.scalars(
        select(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .order_by(RefreshToken.created_at.desc())
    )
    return [
        SessionOut(
            id=r.id,
            created_at=r.created_at,
            expires_at=r.expires_at,
            is_current=(r.token_hash == current_hash),
        )
        for r in rows
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    record = db.get(RefreshToken, session_id)
    if not record or record.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    from datetime import datetime

    if record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
    svc.audit(db, user.id, "auth.session_revoke", str(session_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/sessions", status_code=status.HTTP_204_NO_CONTENT)
def revoke_all_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    svc.revoke_all_refresh_tokens(db, user.id)
    svc.audit(db, user.id, "auth.sessions_revoke_all", str(user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
