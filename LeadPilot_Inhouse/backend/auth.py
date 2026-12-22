import hashlib
import hmac
import ipaddress
import secrets
from urllib.parse import parse_qs, urlencode

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response


_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 64
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")

    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = password_hash.split("$")
        if (
            scheme != "scrypt"
            or int(n) != _SCRYPT_N
            or int(r) != _SCRYPT_R
            or int(p) != _SCRYPT_P
        ):
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        if len(salt) != 16 or len(expected) != _SCRYPT_DKLEN:
            return False
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=_SCRYPT_N,
            r=_SCRYPT_R,
            p=_SCRYPT_P,
            dklen=_SCRYPT_DKLEN,
        )
        return hmac.compare_digest(actual, expected)
    except (AttributeError, TypeError, ValueError):
        return False


class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, testing_auth_bypass_enabled: bool = False):
        super().__init__(app)
        self.testing_auth_bypass_enabled = testing_auth_bypass_enabled

    @staticmethod
    def _is_direct_loopback_request(request: Request) -> bool:
        if any(
            name.lower() == "forwarded"
            or name.lower() == "x-real-ip"
            or name.lower().startswith("x-forwarded-")
            for name in request.headers
        ):
            return False

        client = request.client
        if client is None:
            return False
        try:
            return ipaddress.ip_address(client.host).is_loopback
        except ValueError:
            return False

    async def dispatch(self, request: Request, call_next) -> Response:
        if self.testing_auth_bypass_enabled and self._is_direct_loopback_request(request):
            return await call_next(request)

        path = request.url.path
        if path == "/static" or path.startswith("/static/"):
            return await call_next(request)

        session = request.session
        csrf_token = session.get("csrf_token")
        if not isinstance(csrf_token, str) or not csrf_token:
            csrf_token = secrets.token_urlsafe(32)
            session["csrf_token"] = csrf_token

        if path != "/login" and not session.get("user_id"):
            if path.startswith("/api/"):
                return JSONResponse({"error": "Authentication required."}, status_code=401)
            location = "/login?" + urlencode({"next": path})
            return RedirectResponse(location, status_code=303)

        if request.method.upper() not in _SAFE_METHODS:
            supplied_token = request.headers.get("x-csrf-token")
            if not supplied_token:
                content_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
                if content_type == "application/x-www-form-urlencoded":
                    body = await request.body()
                    try:
                        fields = parse_qs(body.decode("utf-8"), keep_blank_values=True)
                    except UnicodeDecodeError:
                        fields = {}
                    values = fields.get("csrf_token", [])
                    supplied_token = values[0] if values else None

            if not isinstance(supplied_token, str) or not hmac.compare_digest(
                supplied_token, csrf_token
            ):
                if path.startswith("/api/"):
                    return JSONResponse({"error": "CSRF token missing or invalid."}, status_code=403)
                return HTMLResponse("CSRF token missing or invalid.", status_code=403)

        return await call_next(request)
