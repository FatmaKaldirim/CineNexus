"""Local, cookie-authenticated API mounted separately from the read-only catalogue."""

from collections import deque
from datetime import UTC, datetime
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pymongo import ReturnDocument
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.accounts.models import (
    Login, MembershipSummary, Profile, ProfileChanges, Registration, Session,
)
from backend.accounts.passwords import ArgonPasswords
from backend.accounts.service import authenticate, register
from backend.accounts.tokens import COOKIE, COOKIE_PATH, Ticket, Tokens
from backend.errors import Problem, problem_response, register_errors
from backend.storage import DB

ALLOWED_ORIGINS = frozenset(
    f"http://{host}:{port}" for host in ("127.0.0.1", "localhost")
    for port in (5173, 4173, 8000)
)


class LoginBudget:
    """Limit work for this single local server. Do not retain addresses or identifiers."""

    def __init__(self) -> None:
        self._events: deque[float] = deque()
        self._lock = Lock()

    def check(self) -> None:
        with self._lock:
            now = monotonic()
            while self._events and self._events[0] <= now - 60:
                self._events.popleft()
            if len(self._events) >= 12:
                wait = int(60 - (now - self._events[0])) + 1
                raise HTTPException(429, headers={"Retry-After": str(wait)})
            self._events.append(now)


def revoke_current(request: Request, db: DB) -> None:
    """Revoke only the session presented by this browser, including on account switches."""
    ticket = request.app.state.tokens.read(request.cookies.get(COOKIE))
    if ticket:
        db["user_sessions"].delete_one({"_id": ticket.digest, "user_id": ticket.user_id})


def current_session(request: Request, db: DB) -> Session | None:
    """Recheck expiry, session membership, account activation and live role on every read."""
    ticket: Ticket | None = request.app.state.tokens.read(request.cookies.get(COOKIE))
    if ticket is None:
        return None
    row = db["user_sessions"].find_one({
        "_id": ticket.digest, "user_id": ticket.user_id,
        "expires_at": {"$gt": datetime.now(UTC)},
    })
    if not row:
        return None
    account = db["users"].find_one({"_id": ticket.user_id, "is_active": True},
                                   {"password_hash": 0})
    if not account:
        return None
    request.state.owner_id = ticket.user_id
    return Session(user=Profile.model_validate(account), expires_at=ticket.expires_at)


def required(session: Annotated[Session | None, Depends(current_session)]) -> Session:
    if session is None:
        raise HTTPException(401)
    return session


Owner = Annotated[Session, Depends(required)]


def require_admin(owner: Owner) -> None:
    """Use only the account role loaded for this request, never a client-provided role."""
    if owner.user.role != "admin":
        raise HTTPException(403)


def allowed(request: Request) -> bool:
    """Keep credentialed reads and writes on the local application origins."""
    origin = request.headers.get("origin")
    if origin is not None and origin not in ALLOWED_ORIGINS:
        return False
    if request.headers.get("sec-fetch-site") == "cross-site":
        return False
    if request.method in {"GET", "HEAD"}:
        return True
    return (request.headers.get("x-cinenexus") == "web"
            and request.headers.get("content-type", "").split(";")[0].strip() == "application/json")


def create_membership() -> FastAPI:
    """Create route definitions. The parent injects the shared DB during lifespan."""
    api = FastAPI(
        title="CineNexus üyelik", version="1.0.0",
        description="Yerel kullanıcı işlemleri. Yazma için uygulamanın JSON istemcisini kullanın.",
        responses={s: {"model": Problem} for s in (401, 403, 409, 422, 429, 500, 503)},
        swagger_ui_parameters={"validatorUrl": None},
    )
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    register_errors(api)

    @api.middleware("http")
    async def protect(request: Request, call_next):
        response = await call_next(request) if allowed(request) else problem_response(403)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @api.post("/register", status_code=201, summary="Standart kullanıcı oluştur")
    def signup(data: Registration, db: DB) -> Profile:
        api.state.budget.check()
        return register(db, data, api.state.passwords)

    @api.post("/login", summary="Hesaba giriş yap")
    def login(data: Login, db: DB, response: Response, request: Request) -> Session:
        api.state.budget.check()
        checked = authenticate(db, data, api.state.passwords)
        now = datetime.now(UTC)
        row = db["users"].find_one_and_update(
            {"_id": checked["_id"], "is_active": True},
            {"$set": {"last_login_at": now}}, projection={"password_hash": 0},
            return_document=ReturnDocument.AFTER,
        )
        if not row:
            raise HTTPException(401)
        tokens: Tokens = api.state.tokens
        signed, ticket = tokens.issue(row["_id"], now)
        session = Session(user=Profile.model_validate(row), expires_at=ticket.expires_at)
        db["user_sessions"].insert_one({
            "_id": ticket.digest, "user_id": ticket.user_id, "expires_at": ticket.expires_at,
        })
        revoke_current(request, db)
        response.set_cookie(
            COOKIE, signed, max_age=tokens.lifetime, httponly=True, samesite="strict",
            path=COOKIE_PATH, secure=request.url.scheme == "https",
        )
        return session

    @api.post("/logout", status_code=204, summary="Bu tarayıcıdaki oturumu kapat")
    def logout(request: Request, db: DB) -> Response:
        revoke_current(request, db)
        response = Response(status_code=204)
        response.delete_cookie(
            COOKIE, path=COOKIE_PATH, httponly=True,
            samesite="strict", secure=request.url.scheme == "https",
        )
        return response

    @api.get("/session", summary="Geçerli oturumu kontrol et")
    def session_state(session: Annotated[Session | None, Depends(current_session)]) -> Session | None:
        return session

    @api.get("/me", summary="Kendi profilini getir")
    def me(owner: Owner) -> Profile:
        return owner.user

    @api.patch("/me", summary="Kendi profilini düzenle")
    def update_profile(data: ProfileChanges, request: Request, db: DB, owner: Owner) -> Profile:
        changes = data.model_dump(exclude_unset=True)
        changes["updated_at"] = datetime.now(UTC)
        row = db["users"].find_one_and_update(
            {"_id": request.state.owner_id, "is_active": True},
            {"$set": changes}, projection={"password_hash": 0},
            return_document=ReturnDocument.AFTER,
        )
        if not row:
            raise HTTPException(401)
        return Profile.model_validate(row)

    @api.get("/admin/summary", dependencies=[Depends(require_admin)],
             summary="Yönetici için üye sayılarını getir")
    def summary(db: DB) -> MembershipSummary:
        return MembershipSummary(
            total=db["users"].count_documents({}, maxTimeMS=4000),
            active=db["users"].count_documents({"is_active": True}, maxTimeMS=4000),
        )

    return api


def configure(api: FastAPI, db) -> None:
    """Initialize per-process secrets, expensive hashing and attempt limits at startup."""
    api.state.tokens = Tokens.configured()
    api.state.budget = LoginBudget()
    api.state.passwords = ArgonPasswords()
    api.state.db = db
