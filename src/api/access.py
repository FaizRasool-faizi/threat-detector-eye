"""Deny-by-default request policy for the single-site pilot."""

import os
import re
import time
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.websockets import WebSocketDisconnect

from src.auth import SESSION_COOKIE, SESSION_SECONDS, Role, authenticate

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
_LOGIN = "/api/v1/auth/login"
_OPERATOR_ACTION = re.compile(
    r"/api/v1/(?:incidents/[^/]+/(?:verify|dispatch|resolve|false-alarm)"
    r"|incidents/(?:dispatch-all|resolve-all)"
    r"|cameras/[^/]+/(?:start|stop|probe|tamper-check)"
    r"|agents/(?:dispatch-manual|dispatch/manual|debrief|teams/[^/]+/status)"
    r"|gis/project)"
)


def allowed_origins() -> list[str]:
    origins = []
    for value in os.getenv("PERIMETER_ALLOWED_ORIGINS", "").split(","):
        value = value.strip().rstrip("/")
        if value:
            url = urlsplit(value)
            if url.scheme not in {"http", "https"} or not url.netloc or url.path or url.query or url.fragment or "*" in value:
                raise ValueError("PERIMETER_ALLOWED_ORIGINS requires exact HTTP(S) origins")
            origins.append(value)
    return origins


def _protected_role(path: str, method: str) -> Role:
    if method in {"GET", "HEAD"} or path == "/api/v1/auth/logout":
        return Role.VIEWER
    if method == "POST" and _OPERATOR_ACTION.fullmatch(path):
        return Role.OPERATOR
    return Role.ADMIN


class AccessPolicy:
    def __init__(self, app, origins: list[str]):
        self.app = app
        self.origins = set(origins)

    async def __call__(self, scope, receive, send):
        kind = scope["type"]
        if kind not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        path = scope["path"].rstrip("/") or "/"
        method = scope.get("method", "GET")
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        scheme = "https" if scope["scheme"] in {"https", "wss"} else "http"
        local_origin = f"{scheme}://{headers.get('host', '')}"
        if origin and (kind == "websocket" or method not in {"GET", "HEAD"}) and (
            origin != local_origin and origin not in self.origins
        ):
            if kind == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            else:
                await JSONResponse({"detail": "Origin is not permitted"}, status_code=403)(scope, receive, send)
            return
        if kind == "http" and (
            (path in {"/", "/healthz"} and method in {"GET", "HEAD"})
            or (path == _LOGIN and method == "POST")
        ):
            await self.app(scope, receive, send)
            return

        store = scope["app"].state.sessions
        token = HTTPConnection(scope).cookies.get(SESSION_COOKIE)
        principal = await run_in_threadpool(store.identify, token)
        if not principal or principal.role < _protected_role(path, method):
            if kind == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            else:
                status = 403 if principal else 401
                detail = "Insufficient role" if principal else "Authentication required"
                await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)
            return
        scope.setdefault("state", {}).update(principal=principal, perimeter_token=token)

        if kind == "websocket":
            last_check = time.monotonic()

            async def guarded_send(message):
                nonlocal last_check
                if message["type"] == "websocket.send" and time.monotonic() - last_check >= 5:
                    last_check = time.monotonic()
                    if not await run_in_threadpool(store.identify, token):
                        await send({"type": "websocket.close", "code": 1008})
                        raise WebSocketDisconnect(1008)
                await send(message)

            await self.app(scope, receive, guarded_send)
        else:
            await self.app(scope, receive, send)


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256, repr=False)


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    principal = authenticate(request.app.state.accounts, body.username, body.password)
    if not principal:
        raise HTTPException(401, "Invalid credentials")
    store = request.app.state.sessions
    store.revoke(request.cookies.get(SESSION_COOKIE))
    response.set_cookie(
        SESSION_COOKIE, store.issue(principal), max_age=SESSION_SECONDS,
        httponly=True, samesite="strict", secure=(
            request.url.scheme == "https" or os.getenv("PERIMETER_SECURE_COOKIES") == "1"
        ),
    )
    response.headers["Cache-Control"] = "no-store"
    return principal.public()


@router.get("/me")
def me(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return request.state.principal.public()


@router.post("/logout", status_code=204)
def logout(request: Request):
    request.app.state.sessions.revoke(request.state.perimeter_token)
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="strict")
    return response
