"""Centralized HTTPS request layer for OwlNoManSky (no Qt)."""

from __future__ import annotations

import contextlib
import contextvars
import functools
import http.client
import json
import ssl
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

from . import __version__
from .i18n import tr
from .logger import emit

USER_AGENT = f"OwlNoManSky/{__version__} (No Man's Sky Desktop Mod Manager)"
MAX_BODY = 16 * 1024 * 1024
RETRY_WAIT = 1.2
_MAX_RETRY_WAIT = 10.0
_CHUNK = 256 * 1024
_MAX_ERROR_BODY = 64 * 1024
_BUSY_STATUS = {429, 500, 502, 503, 504}
_THIS_COMPUTER = {"127.0.0.1", "localhost", "::1"}
_SECRET_HEADERS = ("Apikey", "Authorization", "Cookie")

_cancel_event: contextvars.ContextVar[threading.Event | None] = contextvars.ContextVar("net_cancel", default=None)


class NetError(RuntimeError):
    """A request failed. kind is offline|timeout|http|cancelled|blocked|too_large|invalid."""

    def __init__(
        self, message: str, kind: str = "", *, status: int | None = None, body: bytes = b"", retry_after: float | None = None
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.body = body
        self.retry_after = retry_after

    @property
    def unreachable(self) -> bool:
        return self.kind in ("offline", "timeout")

    @property
    def temporary(self) -> bool:
        return self.unreachable or self.status in _BUSY_STATUS

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError:
            return None


class NetCancelled(NetError):
    def __init__(self) -> None:
        super().__init__(tr("Cancelled."), "cancelled")


@dataclass(frozen=True)
class Response:
    status: int
    headers: Mapping[str, str]
    body: bytes
    url: str

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError as exc:
            raise NetError(
                tr(
                    "{host} sent an answer OwlNoManSky can't read. Some Wi-Fi networks cause this until you sign in to them.",
                    host=_host(self.url),
                ),
                "invalid",
            ) from exc


class Stream:
    def __init__(self, response: http.client.HTTPResponse, cancel: threading.Event | None) -> None:
        self.status: int = response.status
        self.headers: Mapping[str, str] = response.headers
        self.url: str = response.url
        self._response = response
        self._cancel = cancel

    @property
    def size(self) -> int:
        length = self.headers.get("Content-Length") or ""
        return int(length) if length.isdigit() else 0

    def __iter__(self) -> Iterator[bytes]:
        done = 0
        while True:
            _check(self._cancel)
            try:
                chunk = self._response.read1(_CHUNK)
            except (http.client.HTTPException, OSError) as exc:
                raise _failure(exc, self.url, connected=True) from exc
            if not chunk:
                break
            done += len(chunk)
            yield chunk
        if done < self.size:
            raise _failure(EOFError(f"got {done} of {self.size} bytes"), self.url, connected=True)


@contextlib.contextmanager
def cancelled_by(event: threading.Event) -> Iterator[None]:
    token = _cancel_event.set(event)
    try:
        yield
    finally:
        _cancel_event.reset(token)


@contextlib.contextmanager
def open_stream(
    url: str,
    *,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 20.0,
    cancel: threading.Event | None = None,
    allow_http: bool = False,
) -> Iterator[Stream]:
    cancel = cancel or _cancel_event.get()
    _check(cancel)
    _check_url(url, allow_http)
    req = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT, **(headers or {})}, method=method)
    opener = urllib.request.build_opener(_Redirects(allow_http), urllib.request.HTTPSHandler(context=_ssl_context()))
    try:
        response = opener.open(req, timeout=timeout)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
        raise _failure(exc, url) from exc
    with contextlib.closing(response):
        yield Stream(response, cancel)


def request(
    url: str,
    *,
    method: str = "GET",
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 20.0,
    attempts: int | None = None,
    max_bytes: int = MAX_BODY,
    cancel: threading.Event | None = None,
    allow_http: bool = False,
) -> Response:
    cancel = cancel or _cancel_event.get()
    attempts = attempts or (3 if method == "GET" else 1)
    attempt = 0
    while True:
        attempt += 1
        try:
            with open_stream(
                url, method=method, headers=headers, body=body, timeout=timeout, cancel=cancel, allow_http=allow_http
            ) as stream:
                data = bytearray()
                for chunk in stream:
                    data += chunk
                    if len(data) > max_bytes:
                        raise NetError(tr("{host} sent more data than expected.", host=_host(url)), "too_large")
                return Response(stream.status, stream.headers, bytes(data), stream.url)
        except NetError as exc:
            tries = min(attempts, 2) if exc.kind == "timeout" else attempts
            wait = RETRY_WAIT * attempt if exc.retry_after is None else exc.retry_after
            if not exc.temporary or attempt >= tries or wait > _MAX_RETRY_WAIT:
                raise
            pause(wait, cancel)


def pause(seconds: float, cancel: threading.Event | None = None) -> None:
    cancel = cancel or _cancel_event.get() or threading.Event()
    cancel.wait(seconds)
    _check(cancel)


def _check(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise NetCancelled()


def _host(url: str) -> str:
    try:
        return urlsplit(url).hostname or url
    except ValueError:
        return url


def _check_url(url: str, allow_http: bool) -> None:
    try:
        parts = urlsplit(url)
        scheme, host = parts.scheme.lower(), parts.hostname
    except ValueError:
        scheme = host = None
    if not host or not (scheme == "https" or scheme == "http" and (allow_http or host in _THIS_COMPUTER)):
        raise NetError(tr("This address was not opened because it is not secure: {url}", url=url), "blocked")


@functools.lru_cache(maxsize=1)
def _ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context()


class _Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_http: bool) -> None:
        self._allow_http = allow_http

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl, self._allow_http and not req.full_url.lower().startswith("https:"))
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and _host(newurl) != _host(req.full_url):
            for name in _SECRET_HEADERS:
                new.remove_header(name)
        return new


def _failure(exc: BaseException, url: str, connected: bool = False) -> NetError:
    host = _host(url)
    if isinstance(exc, urllib.error.HTTPError):
        with contextlib.closing(exc):
            try:
                body = exc.read(_MAX_ERROR_BODY)
            except (http.client.HTTPException, OSError):
                body = b""
        emit("DEBUG", f"{host} answered HTTP {exc.code}")
        return NetError(
            tr("{host} answered with error {code}.", host=host, code=exc.code),
            "http",
            status=exc.code,
            body=body,
            retry_after=_retry_after(exc.headers),
        )
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    emit("DEBUG", f"Request to {host} failed: {type(reason).__name__}: {reason}")
    if isinstance(reason, ssl.SSLCertVerificationError):
        return NetError(
            tr(
                "The secure connection to {host} could not be checked. Look at the date and time of this computer, "
                "and at antivirus programs that scan web traffic.",
                host=host,
            ),
            "blocked",
        )
    if isinstance(reason, TimeoutError):
        return NetError(tr("{host} did not answer in time.", host=host), "timeout")
    if isinstance(reason, ValueError):
        return NetError(tr("This address can't be opened: {url}", url=url), "invalid")
    if connected or isinstance(reason, (ConnectionResetError, BrokenPipeError, http.client.HTTPException)):
        return NetError(tr("The connection to {host} was interrupted.", host=host), "offline")
    return NetError(tr("Could not connect to {host}. Check your internet connection.", host=host), "offline")


def _retry_after(headers: Mapping[str, str] | None) -> float | None:
    value = ((headers or {}).get("Retry-After") or "").strip()
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
    except (ValueError, TypeError):
        return None
