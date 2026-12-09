"""
Bearer token reading + the prototype's fixed demo tokens.
Ported from our Assignment 2 API prototype (api-prototype/beav-api/app/auth.py),
written by Leyla Aghayeva. In the prototype these three tokens were the only
way to log in. In beav, people log in with a password and get a real session
token, and the three demo tokens still work in DEV_MODE so the Postman
collection and demos keep working:
    Authorization: Bearer user-a-token   -> greenbaku   (owner of "Green Baku")
    Authorization: Bearer user-b-token   -> helpganja   (owner of "Help Ganja")
    Authorization: Bearer admin-token    -> admin       (platform administrator)
When DEV_MODE is off (production), demo tokens are rejected like any wrong token.
"""
from .errors import ApiError
TOKENS = {
    "user-a-token": "greenbaku",
    "user-b-token": "helpganja",
    "admin-token": "admin",
}
AUTH_HEADER = {"WWW-Authenticate": "Bearer"}
def read_bearer(authorization: str | None) -> str:
    """Return the token from 'Authorization: Bearer <token>' or stop with 401."""
    if not authorization:
        raise ApiError(401, "UNAUTHORIZED", "Authentication token is missing. Send 'Authorization: Bearer <token>'.",
                       headers=AUTH_HEADER)
    scheme, _, token = authorization.partition(" ")
    if scheme != "Bearer" or not token.strip():
        raise ApiError(401, "UNAUTHORIZED", "Authorization header must be in the format 'Bearer <token>'.",
                       headers=AUTH_HEADER)
    return token.strip()
def invalid_token() -> ApiError:
    return ApiError(401, "UNAUTHORIZED", "Authentication token is invalid.", headers=AUTH_HEADER)
