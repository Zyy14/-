from __future__ import annotations

import hmac
import sqlite3

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ..auth import Role, User
from ..repositories import AuditRepository, SessionRepository, UserRepository


router = APIRouter()


def current_user(request: Request) -> User | None:
    cached = getattr(request.state, "user", None)
    if cached is not None:
        return cached
    token = request.cookies.get("dashboard_session", "")
    return SessionRepository(request.app.state.database).resolve(token)


def require_user(request: Request) -> User:
    user = current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="登录后访问")
    return user


def require_admin(request: Request) -> User:
    user = require_user(request)
    if user.role is not Role.ADMIN:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def validate_csrf(request: Request, submitted: str) -> None:
    session_token = request.cookies.get("dashboard_session", "")
    cookie_token = request.cookies.get("dashboard_csrf", "")
    if not submitted or not hmac.compare_digest(cookie_token, submitted):
        raise HTTPException(status_code=403, detail="请求校验失败")
    if not SessionRepository(request.app.state.database).verify_csrf(
        session_token, submitted
    ):
        raise HTTPException(status_code=403, detail="请求校验失败")


def _set_session_cookies(
    response: RedirectResponse, request: Request, token: str, csrf: str
) -> None:
    settings = request.app.state.settings
    max_age = settings.session_hours * 60 * 60
    common = {
        "secure": settings.cookie_secure,
        "samesite": "strict",
        "max_age": max_age,
    }
    response.set_cookie(
        "dashboard_session", token, httponly=True, **common
    )
    response.set_cookie(
        "dashboard_csrf", csrf, httponly=False, **common
    )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if current_user(request) is not None:
        return RedirectResponse("/", status_code=303)
    return request.app.state.templates.TemplateResponse(
        request, "login.html", {"error": None}
    )


@router.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    users = UserRepository(request.app.state.database)
    audit = AuditRepository(request.app.state.database)
    user = users.authenticate(username, password)
    if user is None:
        audit.record(
            actor_id=None,
            action="login.failed",
            target=username.strip(),
            details={"username": username.strip()},
            result="failed",
        )
        return request.app.state.templates.TemplateResponse(
            request,
            "login.html",
            {"error": "账号或密码错误"},
            status_code=401,
        )
    grant = SessionRepository(request.app.state.database).create(
        user, request.app.state.settings.session_hours
    )
    audit.record(
        actor_id=user.id,
        action="login.succeeded",
        target=user.username,
        details={"role": user.role.value},
        result="succeeded",
    )
    response = RedirectResponse("/", status_code=303)
    _set_session_cookies(response, request, grant.token, grant.csrf_token)
    return response


@router.post("/logout")
def logout(request: Request, csrf_token: str = Form(...)):
    user = require_user(request)
    validate_csrf(request, csrf_token)
    SessionRepository(request.app.state.database).revoke(
        request.cookies.get("dashboard_session", "")
    )
    AuditRepository(request.app.state.database).record(
        actor_id=user.id,
        action="logout",
        target=user.username,
        details={},
        result="succeeded",
    )
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie("dashboard_session")
    response.delete_cookie("dashboard_csrf")
    return response


def _users_page(request: Request, *, error: str | None = None, status: int = 200):
    user = require_admin(request)
    users = UserRepository(request.app.state.database).list_users()
    return request.app.state.templates.TemplateResponse(
        request,
        "users.html",
        {"user": user, "users": users, "error": error},
        status_code=status,
    )


@router.get("/system/users", response_class=HTMLResponse)
def users_page(request: Request):
    return _users_page(request)


@router.post("/system/users")
def create_user(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    role: str = Form(...),
    csrf_token: str = Form(...),
):
    actor = require_admin(request)
    validate_csrf(request, csrf_token)
    try:
        created = UserRepository(request.app.state.database).create_user(
            username, password, Role(role)
        )
    except (ValueError, sqlite3.IntegrityError) as exc:
        return _users_page(request, error=str(exc), status=400)
    AuditRepository(request.app.state.database).record(
        actor_id=actor.id,
        action="user.created",
        target=created.username,
        details={"role": created.role.value},
        result="succeeded",
    )
    return RedirectResponse("/system/users", status_code=303)


@router.post("/system/users/{user_id}/active")
def set_user_active(
    user_id: int,
    request: Request,
    active: str = Form(...),
    csrf_token: str = Form(...),
):
    actor = require_admin(request)
    validate_csrf(request, csrf_token)
    users = UserRepository(request.app.state.database)
    target = users.get(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    enabled = active == "1"
    if (
        not enabled
        and target.active
        and target.role is Role.ADMIN
        and users.active_admin_count() <= 1
    ):
        return _users_page(
            request, error="不能停用最后一个管理员", status=400
        )
    users.set_active(user_id, enabled)
    AuditRepository(request.app.state.database).record(
        actor_id=actor.id,
        action="user.active.changed",
        target=target.username,
        details={"active": enabled},
        result="succeeded",
    )
    return RedirectResponse("/system/users", status_code=303)


@router.post("/system/users/{user_id}/password")
def reset_user_password(
    user_id: int,
    request: Request,
    password: str = Form(...),
    csrf_token: str = Form(...),
):
    actor = require_admin(request)
    validate_csrf(request, csrf_token)
    users = UserRepository(request.app.state.database)
    target = users.get(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    try:
        users.reset_password(user_id, password)
    except ValueError as exc:
        return _users_page(request, error=str(exc), status=400)
    AuditRepository(request.app.state.database).record(
        actor_id=actor.id,
        action="user.password.reset",
        target=target.username,
        details={},
        result="succeeded",
    )
    return RedirectResponse("/system/users", status_code=303)
