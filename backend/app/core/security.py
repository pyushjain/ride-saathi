"""Verified identity dependency and per-user rate limiting."""

from typing import Annotated

from fastapi import Depends, Request

from app.core.errors import ApiError


def unauthenticated():
    return ApiError(
        401,
        "UNAUTHENTICATED",
        "Valid Firebase credentials required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def identity(request: Request):
    value = request.headers.get("Authorization", "").split()
    if len(value) != 2 or value[0].lower() != "bearer":
        raise unauthenticated()
    claims = request.app.state.verify_token(value[1])
    if not isinstance(claims.get("uid"), str) or not claims["uid"]:
        raise unauthenticated()
    request.app.state.limiter.check(
        "user:" + claims["uid"], request.app.state.settings.user_rpm
    )
    return claims


Identity = Annotated[dict, Depends(identity)]
