"""Request-level protections for a server that runs on the user's own computer.

1. Trusted hosts: the API only answers to configured host names. This blocks
   "DNS rebinding", where a malicious website makes the browser talk to 127.0.0.1.
2. Client header: every state-changing API request must carry `X-AURA-Client`.
   Browsers cannot add custom headers to cross-site requests without a CORS
   preflight, and AURA allows no cross-origin requests, so other websites cannot
   make AURA approve actions or open things (CSRF protection).
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

CLIENT_HEADER = "X-AURA-Client"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def install_security(app: FastAPI, allowed_hosts: list[str]) -> None:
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
