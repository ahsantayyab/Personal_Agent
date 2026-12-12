"""Login API. Everything else under /api/ needs a valid session cookie."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth import service
from app.modules.auth.service import COOKIE_NAME, SESSION_DAYS, AuthError

router = APIRouter(prefix="/auth", tags=["auth"])


class PasswordIn(BaseModel):
    password: str = Field(max_length=200)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class AuthStatus(BaseModel):
    setup_required: bool
    authenticated: bool


def _set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,
        samesite="strict",
        secure=request.app.state.settings.session_cookie_secure,
        path="/",
    )


@router.get("/status", response_model=AuthStatus)
def status(request: Request, db: Session = Depends(get_db)) -> AuthStatus:
    owner = service.get_owner(db)
    session = service.valid_session(db, request.cookies.get(COOKIE_NAME)) if owner else None
    db.commit()
    return AuthStatus(setup_required=owner is None, authenticated=session is not None)


LOCAL_CLIENTS = {"127.0.0.1", "::1", "localhost"}


@router.post("/setup", response_model=AuthStatus)
def setup(body: PasswordIn, request: Request, response: Response, db: Session = Depends(get_db)):
    # The first password can only be chosen on this computer, never from the network.
    local = request.client is not None and request.client.host in LOCAL_CLIENTS
    if not local and request.app.state.settings.environment != "test":
        raise HTTPException(status_code=403, detail="Set the password on the computer running Alexa first.")
    try:
        service.setup_owner(db, body.password)
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    token = service.create_session(db, request.headers.get("user-agent", ""))
    db.commit()
    _set_cookie(request, response, token)
    return AuthStatus(setup_required=False, authenticated=True)


@router.post("/login", response_model=AuthStatus)
def login(body: PasswordIn, request: Request, response: Response, db: Session = Depends(get_db)):
    throttle: service.LoginThrottle = request.app.state.login_throttle
    if (wait := throttle.check()) > 0:
        raise HTTPException(status_code=429, detail=f"Too many wrong passwords. Try again in {int(wait) + 1} seconds.")
    if not service.check_login(db, body.password):
        throttle.failed()
        raise HTTPException(status_code=401, detail="Wrong password.")
    throttle.succeeded()
    token = service.create_session(db, request.headers.get("user-agent", ""))
    db.commit()
    _set_cookie(request, response, token)
    return AuthStatus(setup_required=False, authenticated=True)


@router.post("/logout", status_code=204)
def logout(request: Request, db: Session = Depends(get_db)) -> Response:
    service.end_session(db, request.cookies.get(COOKIE_NAME))
    db.commit()
    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


@router.post("/password", status_code=204)
def change_password(body: ChangePasswordIn, request: Request, db: Session = Depends(get_db)) -> Response:
    try:
        service.change_password(db, body.current_password, body.new_password, request.cookies.get(COOKIE_NAME))
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return Response(status_code=204)
