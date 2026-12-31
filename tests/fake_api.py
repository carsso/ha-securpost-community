"""An in-memory Securpost API that enforces the rules seen on the real one."""

from __future__ import annotations

import copy
import json
from typing import TYPE_CHECKING, Any

# Home Assistant aliases httpx, which fails if httpx was imported first.
import homeassistant.core  # noqa: F401
import httpx

if TYPE_CHECKING:
    from collections.abc import Callable

COOKIE = "__Secure-better-auth.session_token"
EMAIL = "a@b.c"
PASSWORD = "good"
CODE = "123456"
PHOTO = b"\xff\xd8JPEG"
TRUSTED_ORIGINS = {
    "securpost://",
    "https://user.securpost.com",
    "https://api.securpost.app",
}

DEVICE: dict[str, Any] = {
    "id": "dev-1",
    "name": "Front door",
    "icon": "mailbox",
    "active": True,
    "disconnected": False,
    "status": "OK",
    "shareCode": "ABC123",
    "availableBatchCount": 2,
    "subscription": {"isActive": True},
    "notificationPushEnabled": True,
    "notificationMailEnabled": True,
    "notificationMails": ["me@example.com", "flat@example.com"],
    "remindNotificationEvery": 3,
}
FREE_DEVICE: dict[str, Any] = {
    "id": "dev-2",
    "name": "Free plan",
    "disconnected": False,
    "availableBatchCount": 0,
    "subscription": {"isActive": False},
    "lastHistory": {
        "id": "ev-free",
        "trigger": "DEVICE_INIT",
        "deviceState": "UNKNOWN",
        "deviceContent": None,
        "image": {"state": "UNAVAILABLE", "url": None},
        "battery": {"level": 55, "low": False},
        "createdAt": "2026-09-07T10:11:12+00:00",
    },
}


def event(number: int, **changes: Any) -> dict[str, Any]:
    """Return history entry `ev-<number>`, dated `number` o'clock."""
    when = f"2026-09-08T{number:02}:00:00+00:00"
    return {
        "id": f"ev-{number}",
        "trigger": "DETECTION",
        "deviceState": "MAILBOX_CLOSED",
        "deviceContent": "LETTER",
        "image": {
            "state": "AVAILABLE",
            "resolution": "HIGH",
            "url": f"/media/photos/ev-{number}.jpg",
        },
        "battery": {"level": 87, "low": False},
        "createdAt": when,
        "updatedAt": when,
        **changes,
    }


class FakeSecurpost:
    """Serves one account with the mailboxes and history a test sets."""

    def __init__(self) -> None:
        self.device = copy.deepcopy(DEVICE)
        self.other_devices: list[dict[str, Any]] = []
        self.paired = True
        self.history = [event(9), event(8), event(7)]
        self.sessions = {"tok-stored"}
        self.password = PASSWORD
        self.two_factor: str | None = None
        # Status, body or exception to answer on a path instead of the real thing.
        self.broken: dict[str, int | bytes | Exception] = {}
        self.missing_photos: set[str] = set()
        self.rotate_to: str | None = None
        self.requests: list[httpx.Request] = []
        self.clients: list[httpx.AsyncClient] = []

    def client(self, **options: Any) -> httpx.AsyncClient:
        """Stand in for `httpx.AsyncClient`, wired to this fake."""
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(self.handle), **options
        )
        self.clients.append(client)
        return client

    def calls(self, path_end: str) -> int:
        """Count the requests received on a path."""
        return sum(r.url.path.endswith(path_end) for r in self.requests)

    def devices(self) -> list[dict[str, Any]]:
        """Return the devices snapshot, which only carries the newest event."""
        if not self.paired:
            return self.other_devices
        newest = max(self.history, key=lambda e: e["createdAt"], default=None)
        return [{**self.device, "lastHistory": newest}, *self.other_devices]

    def handle(self, request: httpx.Request) -> httpx.Response:
        """Answer one request."""
        self.requests.append(request)
        path = request.url.path
        cookie = request.headers.get("cookie", "")
        if (
            request.method == "POST"
            and cookie
            and request.headers.get("origin") not in TRUSTED_ORIGINS
        ):
            return httpx.Response(403, json={"message": "Missing or null Origin"})
        for end, answer in self.broken.items():
            if path.endswith(end):
                return _broken_answer(answer)
        if path.startswith("/auth/api/"):
            return self._auth(request, path.removeprefix("/auth/api/"), cookie)
        if not self._signed_in(cookie):
            return httpx.Response(401, json={})
        return self._customer(path)

    def _signed_in(self, cookie: str) -> bool:
        return any(f"{COOKIE}={token}" in cookie for token in self.sessions)

    def _session(self, token: str, body: dict[str, Any]) -> httpx.Response:
        self.sessions.add(token)
        return httpx.Response(
            200, json=body, headers={"set-cookie": f"{COOKIE}={token}; Path=/"}
        )

    def _auth(self, request: httpx.Request, action: str, cookie: str) -> httpx.Response:
        def sign_in() -> httpx.Response:
            body = json.loads(request.content)
            if (body["email"], body["password"]) != (EMAIL, self.password):
                return httpx.Response(
                    401, json={"message": "Invalid email or password"}
                )
            if self.two_factor:
                return httpx.Response(200, json={"twoFactorRedirect": True})
            return self._session("tok-abc", {"redirect": False})

        def send_otp() -> httpx.Response:
            return httpx.Response(200 if self.two_factor == "otp" else 400, json={})

        def verify() -> httpx.Response:
            right_mode = action == f"two-factor/verify-{self.two_factor}"
            if not right_mode or json.loads(request.content)["code"] != CODE:
                return httpx.Response(401, json={"message": "Invalid code"})
            return self._session("tok-2fa", {"status": True})

        def get_session() -> httpx.Response:
            user = {"user": {"id": "u1"}} if self._signed_in(cookie) else None
            return httpx.Response(200, json=user)

        routes: dict[str, Callable[[], httpx.Response]] = {
            "sign-in/email": sign_in,
            "two-factor/send-otp": send_otp,
            "two-factor/verify-otp": verify,
            "two-factor/verify-totp": verify,
            "get-session": get_session,
        }
        return routes[action]()

    def _customer(self, path: str) -> httpx.Response:
        if path == "/customer/user-devices":
            body = {"total": 1, "hasNextPage": False, "userDevices": self.devices()}
            if self.rotate_to:
                return self._session(self.rotate_to, body)
            return httpx.Response(200, json=body)
        if path == "/customer/user-devices/dev-1/history":
            return httpx.Response(200, json={"deviceHistories": self.history})
        if path.startswith("/media/") and path not in self.missing_photos:
            return httpx.Response(200, content=PHOTO)
        return httpx.Response(404, json={})


def _broken_answer(answer: int | bytes | Exception) -> httpx.Response:
    if isinstance(answer, Exception):
        raise answer
    if isinstance(answer, bytes):
        return httpx.Response(200, content=answer)
    return httpx.Response(answer, json={})
