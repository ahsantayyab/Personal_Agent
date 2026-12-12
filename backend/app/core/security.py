"""Request-level protections for a server that runs on the user's own computer.

1. Trusted hosts: the API only answers to configured host names. This blocks
   "DNS rebinding", where a malicious website makes the browser talk to 127.0.0.1.
2. Client header: every state-changing API request must carry `X-Alexa-Client`.
   Browsers cannot add custom headers to cross-site requests without a CORS
   preflight, and Alexa allows no cross-origin requests, so other websites cannot
   make Alexa approve actions or open things (CSRF protection).
3. Login: every /api/ route except health and the login endpoints needs a valid
   session cookie (single owner, see app/modules/auth).
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

CLIENT_HEADER = "X-Alexa-Client"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


PUBLIC_PATHS = {"/api/health", "/api/auth/status", "/api/auth/setup", "/api/auth/login", "/api/auth/logout"}
DOCS_PATHS = {"/api/docs", "/api/openapi.json", "/api/redoc", "/api/docs/oauth2-redirect"}


def install_security(app: FastAPI, allowed_hosts: list[str], *, require_login: bool = True, docs_public: bool = False) -> None:
    from app.modules.auth.service import COOKIE_NAME, valid_session

    public = PUBLIC_PATHS | (DOCS_PATHS if docs_public else set())

    @app.middleware("http")
    async def require_session(request: Request, call_next):
        path = request.url.path
        if require_login and path.startswith("/api/") and path not in public:
            token = request.cookies.get(COOKIE_NAME)
            with request.app.state.session_factory() as db:
                ok = valid_session(db, token) is not None
                db.commit()
            if not ok:
                return JSONResponse({"detail": "Login required"}, status_code=401)
        return await call_next(request)

    @app.middleware("http")
    async def require_client_header(request: Request, call_next):
        if (
            request.method not in SAFE_METHODS
            and request.url.path.startswith("/api/")
            and not request.headers.get(CLIENT_HEADER)
        ):
            return JSONResponse({"detail": "Missing client header"}, status_code=403)
        return await call_next(request)

    # Added last = runs first.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
