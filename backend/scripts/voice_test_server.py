"""Private development UI/proxy for testing voice from a desktop or phone browser.

Run from backend: doppler run -- uv run python scripts/voice_test_server.py
Phone HTTPS: append --https --lan-ip 192.168.1.10, then trust the printed local CA.
This is deliberately separate from the production API and creates only a fixed test user.
"""

import argparse
import asyncio
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.modules.voice.schemas import Location  # noqa: E402

ASSETS = Path(__file__).with_name("voice_test")
TEST_UID = "ride-saathi-voice-browser-test"
SESSION_PATH = re.compile(r"v1/voice/sessions(?:/([0-9a-fA-F-]{36})(/(?:end|turns|conversation|location|actions))?)?\Z")


class Prepare(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: str
    location: Location


class TestIdentity:
    """Mint real Firebase ID tokens without exposing Admin credentials to the browser."""

    def __init__(self):
        self.token = None
        self.expires = 0
        self.lock = asyncio.Lock()

    def _custom_token(self):
        import firebase_admin
        from firebase_admin import auth, credentials

        try:
            app = firebase_admin.get_app("voice-browser-test")
        except ValueError:
            account = os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON")
            credential = credentials.Certificate(json.loads(account)) if account else None
            app = firebase_admin.initialize_app(credential, name="voice-browser-test")
        try:
            user = auth.get_user(TEST_UID, app=app)
        except auth.UserNotFoundError:
            user = auth.create_user(uid=TEST_UID, display_name="Voice Browser Test", app=app)
        if user.disabled:
            raise ValueError("Test identity is disabled")
        return auth.create_custom_token(TEST_UID, app=app).decode()

    async def get(self, client):
        async with self.lock:
            if self.token and monotonic() < self.expires:
                return self.token
            try:
                custom = await asyncio.to_thread(self._custom_token)
                response = await client.post(
                    "https://identitytoolkit.googleapis.com/v1/accounts:signInWithCustomToken",
                    params={"key": os.environ["FIREBASE_WEB_API_KEY"]},
                    json={"token": custom, "returnSecureToken": True}, timeout=15,
                )
                response.raise_for_status()
                data = response.json()
                self.token = data["idToken"]
                self.expires = monotonic() + min(int(data["expiresIn"]), 3600) - 120
            except Exception:
                raise HTTPException(503, "Test login failed. Check Firebase Admin credentials and FIREBASE_WEB_API_KEY in Doppler.") from None
            return self.token


def create_app(api_url, pairing_code, *, secure=False, identity=None, client=None):
    parsed = urlsplit(api_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("API URL must be an HTTP(S) origin")
    api_url = api_url.rstrip("/")
    identity = identity or TestIdentity()
    paired = {}
    pair_attempts = {}

    @asynccontextmanager
    async def lifespan(app):
        app.state.http = client or httpx.AsyncClient(timeout=25, follow_redirects=False)
        yield
        if client is None:
            await app.state.http.aclose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def guard(request, call_next):
        # Cookies never authorize cross-origin writes; no CORS is enabled on this proxy.
        if request.method != "GET":
            origin = request.headers.get("origin")
            if origin and origin != f"{request.url.scheme}://{request.headers.get('host', '')}":
                return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                return JSONResponse({"detail": "JSON required"}, status_code=415)
        if request.url.path.startswith(("/api/", "/dev/")) and request.url.path != "/dev/pair":
            token = request.cookies.get("voice_test")
            if paired.get(token, 0) < monotonic():
                return JSONResponse({"detail": "Enter the pairing code from the server terminal."}, status_code=401)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=(self)"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        return response

    @app.get("/")
    async def index():
        return FileResponse(ASSETS / "index.html")

    @app.get("/assets/{name}")
    async def asset(name: str):
        if name not in {"app.js", "state.mjs", "agent.mjs", "playback.mjs", "style.css"}:
            raise HTTPException(404)
        media = "text/javascript" if name.endswith((".js", ".mjs")) else "text/css"
        return FileResponse(ASSETS / name, media_type=media)

    @app.post("/dev/pair")
    async def pair(request: Request):
        # A random terminal code gates this LAN-accessible identity-minting helper.
        peer = request.client.host if request.client else "unknown"
        attempts, stamp = pair_attempts.get(peer, (0, monotonic()))
        if monotonic() - stamp > 60:
            attempts, stamp = 0, monotonic()
        if attempts >= 10:
            raise HTTPException(429, "Too many attempts. Wait one minute.")
        pair_attempts[peer] = (attempts + 1, stamp)
        body = await request.body()
        if len(body) > 1024:
            raise HTTPException(413)
        try:
            code = json.loads(body).get("code", "")
        except (ValueError, AttributeError):
            raise HTTPException(400, "Invalid pairing request") from None
        if not isinstance(code, str) or not secrets.compare_digest(code, pairing_code):
            raise HTTPException(403, "Incorrect pairing code")
        for key, expiry in list(paired.items()):
            if expiry < monotonic():
                del paired[key]
        if len(paired) >= 32:
            raise HTTPException(429, "Restart the test server to reset paired browsers.")
        token = secrets.token_urlsafe(32)
        paired[token] = monotonic() + 12 * 3600
        response = JSONResponse({"paired": True, "test_uid": TEST_UID})
        response.set_cookie("voice_test", token, httponly=True, secure=secure,
                            samesite="strict", max_age=12 * 3600)
        return response

    async def upstream(request, method, path, *, body=None, headers=None, query=None):
        bearer = await identity.get(request.app.state.http)
        try:
            return await request.app.state.http.request(
                method, api_url + path, headers={"Authorization": "Bearer " + bearer, **(headers or {})},
                json=body, params=query,
            )
        except httpx.HTTPError:
            raise HTTPException(503, "Backend is unreachable or timed out. Check the API/worker and retry.") from None

    @app.post("/dev/prepare")
    async def prepare(request: Request, data: Prepare):
        if data.language not in {"en", "hi", "te"}:
            raise HTTPException(422, "Choose en, hi, or te")
        # All onboarding goes through the real API, for this dedicated test identity only.
        operations = [
            ("POST", "/v1/user", {"preferred_language": data.language}),
            ("PATCH", "/v1/user/profile", {"display_name": "Voice Browser Test"}),
            ("PATCH", "/v1/user/preferences", {"preferred_language": data.language}),
            ("PUT", "/v1/user/home", {"provider": "ola", "provider_place_id": "voice-browser-test-home",
                                      "formatted_address": "Voice browser test location",
                                      "latitude": data.location.latitude, "longitude": data.location.longitude}),
            ("PUT", "/v1/user/onboarding", {"onboarding_step": "completed"}),
        ]
        for method, path, body in operations:
            result = await upstream(request, method, path, body=body)
            if result.is_error:
                return Response(result.content, status_code=result.status_code, media_type="application/json")
        return {"prepared": True, "test_uid": TEST_UID}

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT"])
    async def proxy(path: str, request: Request):
        match = SESSION_PATH.fullmatch(path)
        if not match:
            raise HTTPException(404)
        session_id, suffix = match.groups()
        expected = "PUT" if suffix == "/location" else "POST" if session_id is None or suffix in {"/end", "/actions"} else "GET"
        if request.method != expected:
            raise HTTPException(405)
        raw = await request.body()
        if len(raw) > 16384:
            raise HTTPException(413)
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            raise HTTPException(400, "Invalid JSON") from None
        forwarded = {}
        if "idempotency-key" in request.headers:
            forwarded["Idempotency-Key"] = request.headers["idempotency-key"]
        result = await upstream(request, request.method, "/" + path, body=body,
                                headers=forwarded, query=list(request.query_params.multi_items()))
        headers = {name: result.headers[name] for name in ("Retry-After", "X-Request-ID") if name in result.headers}
        return Response(result.content, status_code=result.status_code,
                        media_type="application/json", headers=headers)

    return app


def lan_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("192.0.2.1", 80))  # Route lookup only; no packet is sent.
            return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def certificate(directory, address):
    """Create a local CA and short-lived server leaf. Never modify OS trust stores."""
    address = str(ipaddress.ip_address(address))
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    ca, ca_key = directory / "dev-ca.crt", directory / "dev-ca.key"
    cert, key = directory / "server.crt", directory / "server.key"

    def openssl(*args):
        subprocess.run(["openssl", *map(str, args)], check=True, capture_output=True)

    if not ca.exists() or not ca_key.exists():
        openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365",
                "-subj", "/CN=Ride Saathi Local Test CA", "-addext", "basicConstraints=critical,CA:TRUE",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-keyout", ca_key, "-out", ca)
        ca_key.chmod(0o600)
    config = directory / "server.ext"
    config.write_text(f"subjectAltName=DNS:localhost,IP:127.0.0.1,IP:{address}\nbasicConstraints=critical,CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n")
    csr = directory / "server.csr"
    openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=Ride Saathi Voice Test", "-keyout", key, "-out", csr)
    key.chmod(0o600)
    openssl("x509", "-req", "-in", csr, "-CA", ca, "-CAkey", ca_key, "-set_serial", str(secrets.randbits(128)),
            "-days", "30", "-extfile", config, "-out", cert)
    return cert, key, ca


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--https", action="store_true", help="Generate a local CA/server certificate")
    parser.add_argument("--lan-ip", default=lan_ip())
    parser.add_argument("--cert", type=Path, help="Use an existing trusted certificate")
    parser.add_argument("--key", type=Path)
    args = parser.parse_args()
    if bool(args.cert) != bool(args.key) or args.https and args.cert:
        parser.error("Use --cert and --key together, or --https")
    cert, key = args.cert, args.key
    if args.https:
        directory = Path(__file__).resolve().parents[2] / ".secrets" / "voice-test"
        cert, key, ca = certificate(directory, args.lan_ip)
        print(f"Trust this public CA certificate on your test device: {ca}")
        print("Share only dev-ca.crt; keep .key files on this computer.")
    code = secrets.token_urlsafe(12)
    scheme = "https" if cert else "http"
    print(f"Desktop: {scheme}://localhost:{args.port}")
    print(f"Phone (same Wi-Fi): {scheme}://{args.lan_ip}:{args.port}")
    if not cert:
        print("Phone microphone needs trusted HTTPS: restart with --https.")
    print(f"Pairing code: {code}", flush=True)
    uvicorn.run(create_app(args.api_url, code, secure=bool(cert)), host=args.host, port=args.port,
                ssl_certfile=str(cert) if cert else None, ssl_keyfile=str(key) if key else None,
                access_log=False, log_level="warning")


if __name__ == "__main__":
    main()
