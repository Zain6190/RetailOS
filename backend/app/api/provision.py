# """Provisioning endpoints called by Fischer Identity (Provisioning -> Generic REST).
# Protected by a shared API key in the X-API-Key header. Passwords are never
# stored here: rows get hashed_password='!AD' and sign-in is checked in AD."""

# import hmac
# import logging
# import re
# from typing import Optional
# from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request
# from pydantic import BaseModel
# from sqlalchemy.orm import Session

# from backend.app.core.config import settings
# from backend.app.core.database import get_db
# from backend.app.models.models import User

# router = APIRouter()
# log = logging.getLogger("uvicorn.error")
# AD_MARKER = "!AD"
# _USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


# def require_api_key(x_api_key: Optional[str] = Header(default=None)):
#     if not settings.PROVISION_API_KEY:
#         raise HTTPException(
#             503, "Provisioning API disabled (PROVISION_API_KEY not set)"
#         )
#     if not x_api_key or not hmac.compare_digest(x_api_key, settings.PROVISION_API_KEY):
#         raise HTTPException(401, "Invalid API key")


# class ProvisionUser(BaseModel):
#     # Identity may send either "username" or only "email" (Account-ID -> email).
#     username: Optional[str] = None
#     first_name: Optional[str] = ""
#     last_name: Optional[str] = ""
#     full_name: Optional[str] = None
#     email: Optional[str] = None
#     role_id: Optional[int] = None
#     active: Optional[bool] = True


# def _resolve(body: "ProvisionUser"):
#     """Return (username, email) from whatever Identity sent."""
#     ident = (body.username or body.email or "").strip()
#     if not ident:
#         # Identity may send only names (the new account has no Account-ID yet):
#         # use the site convention first-initial + last name, e.g. test/user14 -> tuser14
#         first = (body.first_name or "").strip()
#         last = (body.last_name or "").strip()
#         if first and last:
#             ident = re.sub(r"[^A-Za-z0-9._-]", "", first[:1] + last).lower()
#     if not ident:
#         raise HTTPException(422, "username or email required")
#     local = ident.split("@")[0]
#     username = _clean(local)
#     if body.email and "@" in body.email:
#         email = body.email.strip().lower()
#     elif "@" in ident:
#         email = ident.lower()
#     else:
#         email = f"{username}@ficsher.local"
#     return username, email


# def _clean(username: str) -> str:
#     username = (username or "").strip()
#     if "\\" in username:
#         username = username.split("\\")[-1]
#     if not _USERNAME_RE.match(username):
#         raise HTTPException(422, "Invalid username")
#     return username


# def _find(db: Session, username: str):
#     return db.query(User).filter(User.ad_username.ilike(username)).first()


# def _out(u: User):
#     return {
#         "username": u.ad_username,
#         "email": u.email,
#         "full_name": u.full_name,
#         "role_id": u.role_id,
#         "active": bool(u.is_active),
#     }


# def _upsert(db: Session, username: str, email: str, body: ProvisionUser):
#     full = (
#         body.full_name or f"{body.first_name or ''} {body.last_name or ''}"
#     ).strip() or username
#     u = _find(db, username)
#     created = u is None
#     if created:
#         if db.query(User).filter(User.email.ilike(email)).first():
#             raise HTTPException(409, "Email already used by another user")
#         u = User(
#             ad_username=username,
#             email=email,
#             hashed_password=AD_MARKER,
#             full_name=full,
#             role_id=body.role_id or 2,
#             is_active=True if body.active is None else body.active,
#         )
#         db.add(u)
#     else:
#         u.full_name = full
#         if email != u.email:
#             other = (
#                 db.query(User).filter(User.email.ilike(email), User.id != u.id).first()
#             )
#             if other:
#                 raise HTTPException(409, "Email already used by another user")
#             u.email = email
#         if body.role_id:
#             u.role_id = body.role_id
#         if body.active is not None:
#             u.is_active = body.active
#         # never touch an account that is not Identity-managed
#         if u.hashed_password != AD_MARKER:
#             raise HTTPException(409, "Local (non-AD) account; not managed by Identity")
#     db.commit()
#     db.refresh(u)
#     return created, u


# async def _log_raw(request: Request):
#     """Debug: log the raw request exactly as received (no auth headers)."""
#     try:
#         raw = (await request.body()).decode("utf-8", "replace")[:1000]
#     except Exception:
#         raw = "<unreadable>"
#     log.info(
#         "provision raw: %s content-type=%s query=%s body=%r",
#         request.method,
#         request.headers.get("content-type"),
#         dict(request.query_params),
#         raw,
#     )


# @router.post(
#     "/users",
#     status_code=200,
#     dependencies=[Depends(_log_raw), Depends(require_api_key)],
# )
# def create_user(
#     body: ProvisionUser = Body(default_factory=ProvisionUser),
#     db: Session = Depends(get_db),
#     q_username: Optional[str] = Query(None, alias="username"),
#     q_email: Optional[str] = Query(None, alias="email"),
#     q_first: Optional[str] = Query(None, alias="first_name"),
#     q_last: Optional[str] = Query(None, alias="last_name"),
# ):
#     """Create the user, or update it if it already exists (idempotent).

#     Values may come in the JSON body, or in the query string (used when the
#     provisioning tool cannot place fields in the body)."""
#     body.username = body.username or q_username
#     body.email = body.email or q_email
#     body.first_name = body.first_name or q_first or ""
#     body.last_name = body.last_name or q_last or ""
#     log.info("provision create/update request: %s", body.model_dump())
#     username, email = _resolve(body)
#     created, u = _upsert(db, username, email, body)
#     return {"result": "created" if created else "updated", **_out(u)}


# @router.put("/users/{username}", dependencies=[Depends(require_api_key)])
# def modify_user(username: str, body: ProvisionUser, db: Session = Depends(get_db)):
#     username = _clean(username)
#     if not _find(db, username):
#         raise HTTPException(404, "User not found")
#     _, email = _resolve(ProvisionUser(username=username, email=body.email))
#     log.info("provision modify: %s %s", username, body.model_dump())
#     _, u = _upsert(db, username, email, body)
#     return {"result": "updated", **_out(u)}


# @router.get("/users/{username}", dependencies=[Depends(require_api_key)])
# def get_user(username: str, db: Session = Depends(get_db)):
#     u = _find(db, _clean(username))
#     if not u:
#         raise HTTPException(404, "User not found")
#     return _out(u)


# @router.delete("/users/{username}", dependencies=[Depends(require_api_key)])
# @router.post("/users/{username}/deactivate", dependencies=[Depends(require_api_key)])
# def deactivate_user(username: str, db: Session = Depends(get_db)):
#     """Leaver: keep the row (history stays intact) but block sign-in."""
#     u = _find(db, _clean(username))
#     if not u:
#         raise HTTPException(404, "User not found")
#     if u.hashed_password != AD_MARKER:
#         raise HTTPException(409, "Local (non-AD) account; not managed by Identity")
#     u.is_active = False
#     db.commit()
#     return {"result": "deactivated", **_out(u)}
"""Provisioning endpoints called by Fischer Identity (Provisioning -> Generic REST).
Protected by a shared API key in the X-API-Key header. Passwords are never
stored here: rows get hashed_password='!AD' and sign-in is checked in AD."""

import hmac
import logging
import re
from typing import Optional
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.models.models import User

router = APIRouter()
log = logging.getLogger("uvicorn.error")
AD_MARKER = "!AD"
_USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def require_api_key(x_api_key: Optional[str] = Header(default=None)):
    if not settings.PROVISION_API_KEY:
        raise HTTPException(
            503, "Provisioning API disabled (PROVISION_API_KEY not set)"
        )
    if not x_api_key or not hmac.compare_digest(x_api_key, settings.PROVISION_API_KEY):
        raise HTTPException(401, "Invalid API key")


class ProvisionUser(BaseModel):
    # Identity may send either "username" or only "email" (Account-ID -> email).
    username: Optional[str] = None
    first_name: Optional[str] = ""
    last_name: Optional[str] = ""
    full_name: Optional[str] = None
    email: Optional[str] = None
    role_id: Optional[int] = None
    active: Optional[bool] = True


def _resolve(body: "ProvisionUser"):
    """Return (username, email) from whatever Identity sent."""
    ident = (body.username or body.email or "").strip()
    if not ident:
        # Identity may send only names (the new account has no Account-ID yet):
        # use the site convention first-initial + last name, e.g. test/user14 -> tuser14
        first = (body.first_name or "").strip()
        last = (body.last_name or "").strip()
        if first and last:
            ident = re.sub(r"[^A-Za-z0-9._-]", "", first[:1] + last).lower()
    if not ident:
        raise HTTPException(422, "username or email required")
    local = ident.split("@")[0]
    username = _clean(local)
    if body.email and "@" in body.email:
        email = body.email.strip().lower()
    elif "@" in ident:
        email = ident.lower()
    else:
        email = f"{username}@ficsher.local"
    return username, email


def _clean(username: str) -> str:
    username = (username or "").strip()
    if "\\" in username:
        username = username.split("\\")[-1]
    if not _USERNAME_RE.match(username):
        raise HTTPException(422, "Invalid username")
    return username


def _find(db: Session, username: str):
    return db.query(User).filter(User.ad_username.ilike(username)).first()


def _out(u: User):
    first, _, last = (u.full_name or "").partition(" ")
    out = {
        "username": u.ad_username,
        "email": u.email,
        "full_name": u.full_name,
        "role_id": u.role_id,
        "active": bool(u.is_active),
    }
    # Same shape as the Studio schema (entry node /user) so the REST connector finds the record
    out["user"] = {
        "username": u.ad_username,
        "email": u.email,
        "first_name": first,
        "last_name": last,
    }
    return out


def _upsert(db: Session, username: str, email: str, body: ProvisionUser):
    full = (
        body.full_name or f"{body.first_name or ''} {body.last_name or ''}"
    ).strip() or username
    u = _find(db, username)
    created = u is None
    if created:
        if db.query(User).filter(User.email.ilike(email)).first():
            raise HTTPException(409, "Email already used by another user")
        u = User(
            ad_username=username,
            email=email,
            hashed_password=AD_MARKER,
            full_name=full,
            role_id=body.role_id or 2,
            is_active=True if body.active is None else body.active,
        )
        db.add(u)
    else:
        u.full_name = full
        if email != u.email:
            other = (
                db.query(User).filter(User.email.ilike(email), User.id != u.id).first()
            )
            if other:
                raise HTTPException(409, "Email already used by another user")
            u.email = email
        if body.role_id:
            u.role_id = body.role_id
        if body.active is not None:
            u.is_active = body.active
        # never touch an account that is not Identity-managed
        if u.hashed_password != AD_MARKER:
            raise HTTPException(409, "Local (non-AD) account; not managed by Identity")
    db.commit()
    db.refresh(u)
    return created, u


async def _log_raw(request: Request):
    """Debug: log the raw request exactly as received (no auth headers)."""
    try:
        raw = (await request.body()).decode("utf-8", "replace")[:1000]
    except Exception:
        raw = "<unreadable>"
    log.info(
        "provision raw: %s content-type=%s query=%s body=%r",
        request.method,
        request.headers.get("content-type"),
        dict(request.query_params),
        raw,
    )


@router.post(
    "/users",
    status_code=200,
    dependencies=[Depends(_log_raw), Depends(require_api_key)],
)
def create_user(
    body: ProvisionUser = Body(default_factory=ProvisionUser),
    db: Session = Depends(get_db),
    q_username: Optional[str] = Query(None, alias="username"),
    q_email: Optional[str] = Query(None, alias="email"),
    q_first: Optional[str] = Query(None, alias="first_name"),
    q_last: Optional[str] = Query(None, alias="last_name"),
):
    """Create the user, or update it if it already exists (idempotent).

    Values may come in the JSON body, or in the query string (used when the
    provisioning tool cannot place fields in the body)."""
    body.username = body.username or q_username
    body.email = body.email or q_email
    body.first_name = body.first_name or q_first or ""
    body.last_name = body.last_name or q_last or ""
    log.info("provision create/update request: %s", body.model_dump())
    username, email = _resolve(body)
    created, u = _upsert(db, username, email, body)
    return {"result": "created" if created else "updated", **_out(u)}


@router.put("/users/{username}", dependencies=[Depends(require_api_key)])
def modify_user(username: str, body: ProvisionUser, db: Session = Depends(get_db)):
    username = _clean(username)
    if not _find(db, username):
        raise HTTPException(404, "User not found")
    _, email = _resolve(ProvisionUser(username=username, email=body.email))
    log.info("provision modify: %s %s", username, body.model_dump())
    _, u = _upsert(db, username, email, body)
    return {"result": "updated", **_out(u)}


@router.get("/users/{username}", dependencies=[Depends(require_api_key)])
def get_user(username: str, db: Session = Depends(get_db)):
    u = _find(db, _clean(username))
    if not u:
        raise HTTPException(404, "User not found")
    return _out(u)


@router.delete("/users/{username}", dependencies=[Depends(require_api_key)])
@router.post("/users/{username}/deactivate", dependencies=[Depends(require_api_key)])
def deactivate_user(username: str, db: Session = Depends(get_db)):
    """Leaver: keep the row (history stays intact) but block sign-in."""
    u = _find(db, _clean(username))
    if not u:
        raise HTTPException(404, "User not found")
    if u.hashed_password != AD_MARKER:
        raise HTTPException(409, "Local (non-AD) account; not managed by Identity")
    u.is_active = False
    db.commit()
    return {"result": "deactivated", **_out(u)}


@router.delete("/users", dependencies=[Depends(require_api_key)])
@router.post("/users/deactivate", dependencies=[Depends(require_api_key)])
def deactivate_by_query(
    db: Session = Depends(get_db),
    username: Optional[str] = Query(None),
    email: Optional[str] = Query(None),
    first_name: Optional[str] = Query(None),
    last_name: Optional[str] = Query(None),
):
    """Leaver by query string (used when the tool has no Account-ID for the user):
    same username rules as create, e.g. first_name=test&last_name=user15 -> tuser15."""
    log.info(
        "provision deactivate request: %s %s %s %s",
        username,
        email,
        first_name,
        last_name,
    )
    name, _ = _resolve(
        ProvisionUser(
            username=username,
            email=email,
            first_name=first_name or "",
            last_name=last_name or "",
        )
    )
    return deactivate_user(name, db)


@router.get("/users", dependencies=[Depends(require_api_key)])
def list_ad_users(db: Session = Depends(get_db)):
    """AD-managed accounts (for the reconcile script). Never returns passwords/hashes."""
    rows = db.query(User).filter(User.hashed_password == AD_MARKER).all()
    return [{"username": r.ad_username, "active": bool(r.is_active)} for r in rows]
