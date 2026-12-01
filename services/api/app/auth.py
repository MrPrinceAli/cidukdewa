"""Authentication for the local single-user MVP.

Production uses Supabase Auth. Locally we authenticate against the seeded user
using credentials from the environment, then store a signed session cookie. The
workspace and role are resolved server-side; the client never sets them.
"""
from __future__ import annotations

import hmac
import sqlite3

from fastapi import HTTPException, Request

from .config import get_settings
from .db import get_default_user, get_default_workspace


def verify_credentials(email: str, password: str) -> bool:
    settings = get_settings()
    email_ok = hmac.compare_digest(email.strip().lower(), settings.dev_user_email.strip().lower())
    pass_ok = hmac.compare_digest(password, settings.dev_user_password)
    return email_ok and pass_ok


def login_session(request: Request, conn: sqlite3.Connection, email: str) -> None:
    user = get_default_user(conn)
    workspace = get_default_workspace(conn)
    request.session.clear()
    request.session["user_id"] = user["id"]
    request.session["workspace_id"] = workspace["id"]
    request.session["email"] = user["email"]
    request.session["role"] = user["role"]


def logout_session(request: Request) -> None:
    request.session.clear()


def session_user(request: Request) -> dict | None:
    user_id = request.session.get("user_id")
    workspace_id = request.session.get("workspace_id")
    if not user_id or not workspace_id:
        return None
    return {
        "user_id": user_id,
        "workspace_id": workspace_id,
        "email": request.session.get("email", ""),
        "role": request.session.get("role", "analyst"),
    }


class NotAuthenticated(Exception):
    pass


def require_user(request: Request) -> dict:
    user = session_user(request)
    if not user:
        raise NotAuthenticated()
    return user


def require_api_user(request: Request) -> dict:
    user = session_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Autentikasi diperlukan")
    return user
