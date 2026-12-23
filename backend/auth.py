from collections import deque
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import re
import secrets
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

import config as cfg
import database as db

router = APIRouter(prefix="/api/auth")
cookie = "activity_session"
duration = timedelta(hours=cfg.SESSION_DURATION_HOURS)
failures = deque()
login_lock = Lock()
duplicate = "An account with this email already exists. Please sign in."


class Credentials(BaseModel):
    email: str
    password: str


class Registration(Credentials):
    company_name: str
    confirm_password: str


def normalize(email: str) -> str:
    email = email.strip().lower()
    local, _, domain = email.partition("@")
    if (
        len(email) > 254
        or len(local) > 64
        or not re.fullmatch(
            r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*", local
        )
        or "." not in domain
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
            for part in domain.split(".")
        )
    ):
        raise HTTPException(422, "Enter a valid email address.")
    return email


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def get_current_user(request: Request) -> dict:
    token = request.cookies.get(cookie)
    if token:
        key = digest(token)
        users = db.session_user(key, datetime.now(UTC).isoformat())
        if users:
            return users[0]
        db.logout(key)
    raise HTTPException(401, "Please sign in.")


CurrentUser = Annotated[dict, Depends(get_current_user)]


def sign_in(user: dict, request: Request, response: Response):
    old = request.cookies.get(cookie)
    if old:
        db.logout(digest(old))
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    db.create_session(
        digest(token), user["id"], now.isoformat(), (now + duration).isoformat()
    )
    response.set_cookie(
        cookie,
        token,
        max_age=int(duration.total_seconds()),
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        path="/",
    )
    return {field: user[field] for field in ("id", "email", "company_name")}


@router.post("/signup")
def signup(data: Registration, request: Request, response: Response):
    company = data.company_name.strip()
    if not 2 <= len(company) <= 100:
        raise HTTPException(422, "Company name must contain 2 to 100 characters.")
    email = normalize(data.email)
    if email == cfg.HOST_EMAIL:
        raise HTTPException(409, duplicate)
    password = data.password
    if not 8 <= len(password) <= 128 or not all(
        re.search(pattern, password)
        for pattern in (r"[A-Z]", r"[a-z]", r"[0-9]", r"[^a-zA-Z0-9\s]")
    ):
        raise HTTPException(422, "Password does not meet the requirements.")
    if password != data.confirm_password:
        raise HTTPException(422, "Passwords do not match.")
    # Temporary local demo only. Replace with password hashing before real use.
    rows = db.register(company, email, password)
    if not rows:
        raise HTTPException(409, duplicate)
    return sign_in(rows[0], request, response)


@router.post("/login")
def login(data: Credentials, request: Request, response: Response):
    email = normalize(data.email)
    with login_lock:
        now = monotonic()
        while failures and failures[0] <= now - 60:
            failures.popleft()
        if len(failures) >= 10:
            raise HTTPException(429, "Too many attempts. Try again in one minute.")
        user = db.user_by_email(email)
        if not user or user["password"] != data.password:
            failures.append(now)
            raise HTTPException(401, "Invalid email or password.")
    return sign_in(user, request, response)


@router.get("/me")
def me(user: CurrentUser):
    return user


@router.post("/logout")
def logout(request: Request, response: Response):
    db.logout(digest(request.cookies.get(cookie, "")))
    response.delete_cookie(
        cookie,
        path="/",
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
    )
    return {"ok": True}
