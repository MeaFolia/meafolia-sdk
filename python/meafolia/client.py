"""Stdlib-only client for MeaFolia public RFC 9727 discovery and anonymous scheduling.

Design guarantees:
- Zero third-party dependencies (Python 3.8+);
- HTTPS required for remote hosts; plaintext HTTP allowed strictly for loopback testing;
- Supports both direct API origin (https://api.meafolia.com) and trusted web-to-API
  discovery (https://meafolia.com -> https://api.meafolia.com) while rejecting foreign hosts;
- Supports controlled HTTPS proxy tunneling via HTTPS_PROXY / https_proxy (honoring NO_PROXY)
  or explicit proxy_url without leaking credentials;
- No cookies, no redirects, no embedded credentials, no personal data fields;
- Validates strict anonymous minute-offset input before any network call.
"""
from dataclasses import dataclass
import http.client
import ipaddress
import json
import os
import re
from typing import Dict, List, Optional, Sequence, Tuple, Union
from urllib.parse import urlsplit

DEFAULT_MODULE = "schedule.find_slots"
DEFAULT_VERSION = "1.0.0"
MAX_DOCUMENT = 131072
MAX_INPUT = 4096

_MODULE_RX = re.compile(r"^[a-z][a-z0-9-]{0,30}(?:\.[a-z][a-z0-9_]{0,30}){1,4}$")
_SEMVER_RX = re.compile(r"^(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}$")
_TAG_RX = re.compile(r"^[a-z_]{1,32}$")
_HOST_RX = re.compile(r"^[a-z0-9.-]+$")


class MeaFoliaError(Exception):
    """Structured SDK error with stable code and retry metadata (never echoes secrets)."""

    def __init__(
        self,
        code: str,
        *,
        status: Optional[int] = None,
        retryable: bool = False,
        retry_after: Optional[int] = None,
    ):
        super().__init__(code)
        self.code = code
        self.status = status
        self.retryable = bool(retryable)
        self.retry_after = retry_after


@dataclass(frozen=True)
class TimeWindow:
    start_minute: int
    end_minute: int

    def to_dict(self) -> Dict[str, int]:
        return {"start_minute": self.start_minute, "end_minute": self.end_minute}


@dataclass(frozen=True)
class PublicModuleInfo:
    module: str
    version: str
    tag: str
    operation: str
    data_class: str
    effect: str
    fee_minor: int
    title: str = ""
    publisher: str = ""


@dataclass(frozen=True)
class SlotResult:
    module: str
    version: str
    slot: Optional[TimeWindow]
    reason: str
    fee_minor: int

    def to_dict(self) -> dict:
        return {
            "module": self.module,
            "version": self.version,
            "slot": self.slot.to_dict() if self.slot is not None else None,
            "reason": self.reason,
            "fee_minor": self.fee_minor,
        }


def _strict_json_loads(raw: bytes):
    def _unique(pairs):
        obj = {}
        for k, v in pairs:
            if k in obj:
                raise MeaFoliaError("invalid_response")
            obj[k] = v
        return obj

    def _reject_const(_val):
        raise MeaFoliaError("invalid_response")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject_const)
    except MeaFoliaError:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise MeaFoliaError("invalid_response") from None


def validate_scheduling_input(
    windows: Sequence[Union[TimeWindow, Dict[str, int]]],
    duration_minutes: int,
) -> Dict[str, object]:
    """Validate anonymous UTC minute-offset windows (2..8) and duration (1..240)."""
    if type(duration_minutes) is not int or not (1 <= duration_minutes <= 240):
        raise MeaFoliaError("invalid_request")
    if not isinstance(windows, (list, tuple)) or not (2 <= len(windows) <= 8):
        raise MeaFoliaError("invalid_request")
    normalized: List[Dict[str, int]] = []
    for item in windows:
        if isinstance(item, TimeWindow):
            a, b = item.start_minute, item.end_minute
        elif type(item) is dict and set(item.keys()) == {"start_minute", "end_minute"}:
            a, b = item["start_minute"], item["end_minute"]
        else:
            raise MeaFoliaError("invalid_request")
        if type(a) is not int or type(b) is not int or not (0 <= a < b <= 1440):
            raise MeaFoliaError("invalid_request")
        normalized.append({"start_minute": a, "end_minute": b})
    return {"windows": normalized, "duration_minutes": duration_minutes}


def find_common_slot(
    windows: Sequence[Union[TimeWindow, Dict[str, int]]],
    duration_minutes: int,
) -> SlotResult:
    """Offline pure-compute implementation matching schedule.find_slots@1.0.0."""
    clean = validate_scheduling_input(windows, duration_minutes)
    win_list = clean["windows"]
    start = max(w["start_minute"] for w in win_list)  # type: ignore[index]
    stop = min(w["end_minute"] for w in win_list)     # type: ignore[index]
    if start + duration_minutes <= stop:
        slot = TimeWindow(start, start + duration_minutes)
        return SlotResult(DEFAULT_MODULE, DEFAULT_VERSION, slot, "found", 0)
    return SlotResult(DEFAULT_MODULE, DEFAULT_VERSION, None, "no_overlap", 0)


def _is_loopback_host(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _is_ip_host(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _parse_origin(origin: str) -> Tuple[str, str, str, Optional[int], type]:
    if not isinstance(origin, str) or not origin.isascii() or not all(32 < ord(c) < 127 for c in origin):
        raise MeaFoliaError("invalid_origin")
    u = urlsplit(origin)
    if (
        u.path not in ("", "/")
        or u.query
        or u.fragment
        or not u.hostname
        or u.username is not None
        or u.password is not None
        or u.port == 0
        or not _HOST_RX.fullmatch(u.hostname)
    ):
        raise MeaFoliaError("invalid_origin")
    expected_netloc = u.hostname + ((":" + str(u.port)) if u.port is not None else "")
    if u.netloc != expected_netloc or origin != u.scheme + "://" + u.netloc + u.path:
        raise MeaFoliaError("invalid_origin")
    if not (u.scheme == "https" or (u.scheme == "http" and _is_loopback_host(u.hostname))):
        raise MeaFoliaError("invalid_origin")
    conn_cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    return origin.rstrip("/"), u.scheme, u.hostname, u.port, conn_cls


def _trusted_api_origin(entry, candidate_origin: str, explicit_api=None):
    try:
        cand = _parse_origin(candidate_origin)
    except MeaFoliaError:
        return None
    if cand[0] == entry[0]:
        return cand
    if explicit_api is not None and cand[0] == explicit_api[0]:
        return cand
    if (
        entry[1] == "https"
        and cand[1] == "https"
        and entry[3] is None
        and cand[3] is None
        and not _is_ip_host(entry[2])
        and not entry[2].endswith(".invalid")
        and cand[2] == "api." + entry[2]
    ):
        return cand
    return None


def _proxy_bypassed(host: str) -> bool:
    if _is_loopback_host(host):
        return True
    raw = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
    if not raw.strip():
        return False
    low = host.lower()
    for token in raw.split(","):
        item = token.strip().lower()
        if not item:
            continue
        if item == "*":
            return True
        if ":" in item and not item.startswith("["):
            item = item.split(":", 1)[0]
        if item.startswith("."):
            if low == item[1:] or low.endswith(item):
                return True
        elif low == item or low.endswith("." + item):
            return True
    return False


def _resolve_https_proxy(scheme: str, host: str, explicit_proxy: Optional[str] = None) -> Optional[Tuple[str, int]]:
    if scheme != "https" or _proxy_bypassed(host):
        return None
    raw = explicit_proxy if explicit_proxy is not None else (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or "")
    raw = raw.strip()
    if not raw:
        return None
    if "://" not in raw:
        raw = "http://" + raw
    u = urlsplit(raw)
    if u.scheme not in ("http", "https") or not u.hostname or u.username is not None or u.password is not None:
        raise MeaFoliaError("invalid_proxy")
    port = u.port or (443 if u.scheme == "https" else 8080)
    return u.hostname, port


class MeaFoliaClient:
    """HTTP client for MeaFolia public RFC 9727 discovery and anonymous scheduling."""

    def __init__(
        self,
        origin: str,
        *,
        api_origin: Optional[str] = None,
        timeout: float = 5.0,
        proxy_url: Optional[str] = None,
        connection_factory=None,
    ):
        self._entry = _parse_origin(origin)
        self._explicit_api = _parse_origin(api_origin) if api_origin else None
        self._api = self._explicit_api or self._entry
        self.origin = self._entry[0]
        self.api_origin = self._api[0]
        self.timeout = float(timeout)
        self._proxy_url = proxy_url
        self._connection_factory = connection_factory

    def _open_connection(self, target):
        _, scheme, host, port, conn_cls = target
        factory = self._connection_factory or conn_cls
        proxy = _resolve_https_proxy(scheme, host, self._proxy_url)
        if proxy is not None:
            conn = factory(proxy[0], proxy[1], timeout=self.timeout)
            conn.set_tunnel(host, port or 443)
            return conn
        return factory(host, port, timeout=self.timeout)

    def _request_json_target(self, target, path: str, body: Optional[bytes] = None, media: str = "application/json") -> dict:
        conn = self._open_connection(target)
        headers = {"Accept": media, "Connection": "close"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            conn.request("GET" if body is None else "POST", path, body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read(MAX_DOCUMENT + 1)
            if len(raw) > MAX_DOCUMENT:
                raise MeaFoliaError("invalid_response", status=resp.status)
            if resp.status != 200:
                retry_after = None
                ra_raw = resp.headers.get("Retry-After")
                if ra_raw and ra_raw.isdigit():
                    retry_after = int(ra_raw)
                code = {
                    400: "invalid_request",
                    404: "not_found",
                    413: "invalid_request",
                    429: "rate_limited",
                    503: "unavailable",
                }.get(resp.status, "unexpected_status")
                retryable = resp.status in (429, 503)
                try:
                    err_obj = _strict_json_loads(raw)
                    if isinstance(err_obj, dict) and isinstance(err_obj.get("code"), str):
                        code = err_obj["code"]
                        if isinstance(err_obj.get("retryable"), bool):
                            retryable = err_obj["retryable"]
                except MeaFoliaError:
                    pass
                raise MeaFoliaError(code, status=resp.status, retryable=retryable, retry_after=retry_after)
            if resp.headers.get_content_type() != media:
                raise MeaFoliaError("invalid_response", status=resp.status)
            data = _strict_json_loads(raw)
            if not isinstance(data, dict):
                raise MeaFoliaError("invalid_response", status=resp.status)
            return data
        except MeaFoliaError:
            raise
        except (OSError, http.client.HTTPException):
            raise MeaFoliaError("unavailable", retryable=True) from None
        finally:
            conn.close()

    def _request_json(self, path: str, body: Optional[bytes] = None, media: str = "application/json") -> dict:
        return self._request_json_target(self._api, path, body=body, media=media)

    def list_modules(self, tag: Optional[str] = None) -> List[PublicModuleInfo]:
        path = "/v1/public/modules"
        if tag is not None:
            if not isinstance(tag, str) or not _TAG_RX.fullmatch(tag):
                raise MeaFoliaError("invalid_request")
            path = path + "?tag=" + tag
        data = self._request_json(path)
        rows = data.get("modules")
        if not isinstance(rows, list):
            raise MeaFoliaError("invalid_response")
        out: List[PublicModuleInfo] = []
        for m in rows:
            if not isinstance(m, dict):
                raise MeaFoliaError("invalid_response")
            try:
                out.append(
                    PublicModuleInfo(
                        module=str(m["module"]),
                        version=str(m["version"]),
                        tag=str(m["tag"]),
                        operation=str(m["operation"]),
                        data_class=str(m["data_class"]),
                        effect=str(m["effect"]),
                        fee_minor=int(m["fee_minor"]),
                        title=str(m.get("title") or ""),
                        publisher=str(m.get("publisher") or ""),
                    )
                )
            except (KeyError, TypeError, ValueError):
                raise MeaFoliaError("invalid_response") from None
        return out

    def discover(self, *, module: str = DEFAULT_MODULE, version: str = DEFAULT_VERSION) -> PublicModuleInfo:
        """Perform full RFC 9727 discovery -> OpenAPI check -> public catalog verification."""
        index = self._request_json_target(self._entry, "/.well-known/api-catalog", media="application/linkset+json")
        try:
            matched = []
            for row in index["linkset"]:
                anchor = row["anchor"]
                if not isinstance(anchor, str) or not anchor.endswith("/v1/public"):
                    continue
                cand = _trusted_api_origin(self._entry, anchor[:-len("/v1/public")], self._explicit_api)
                if cand is not None:
                    matched.append((row, cand))
            if len(matched) != 1:
                raise MeaFoliaError("unknown_catalog")
            link_row, api_target = matched[0]
            desc = link_row["service-desc"]
            if len(desc) != 1 or desc[0]["href"] != api_target[0] + "/openapi.json":
                raise MeaFoliaError("unknown_description")
        except MeaFoliaError:
            raise
        except (KeyError, IndexError, TypeError):
            raise MeaFoliaError("invalid_response") from None

        spec = self._request_json_target(api_target, "/openapi.json")
        try:
            if spec["servers"][0]["url"].rstrip("/") != api_target[0]:
                raise MeaFoliaError("unexpected_server")
            for p, verb, op in (
                ("/v1/public/modules", "get", "searchPublic"),
                ("/v1/public/runs", "post", "runPublic"),
            ):
                entry = spec["paths"][p][verb]
                if entry["operationId"] != op or entry["security"] != []:
                    raise MeaFoliaError("changed_contract")
        except MeaFoliaError:
            raise
        except (KeyError, IndexError, TypeError):
            raise MeaFoliaError("invalid_response") from None

        self._api = api_target
        self.api_origin = api_target[0]

        matches = [m for m in self.list_modules(tag="scheduling") if (m.module, m.version) == (module, version)]
        if len(matches) != 1:
            raise MeaFoliaError("not_found")
        info = matches[0]
        if (
            info.operation != "runPublic"
            or info.effect != "none"
            or info.data_class != "minute_offsets_only"
            or info.fee_minor != 0
        ):
            raise MeaFoliaError("policy_mismatch")
        return info

    def find_slots(
        self,
        windows: Sequence[Union[TimeWindow, Dict[str, int]]],
        duration_minutes: int,
        *,
        module: str = DEFAULT_MODULE,
        version: str = DEFAULT_VERSION,
        verify_discovery: bool = True,
    ) -> SlotResult:
        if not isinstance(module, str) or not _MODULE_RX.fullmatch(module):
            raise MeaFoliaError("invalid_request")
        if not isinstance(version, str) or not _SEMVER_RX.fullmatch(version):
            raise MeaFoliaError("invalid_request")
        clean_input = validate_scheduling_input(windows, duration_minutes)
        payload = json.dumps(
            {"module": module, "version": version, "input": clean_input},
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        if len(payload) > MAX_INPUT:
            raise MeaFoliaError("invalid_request")
        if verify_discovery:
            self.discover(module=module, version=version)

        data = self._request_json("/v1/public/runs", body=payload)
        try:
            if (
                data["module"] != module
                or data["version"] != version
                or type(data["fee_minor"]) is not int
                or data["fee_minor"] != 0
                or data["reason"] not in ("found", "no_overlap")
            ):
                raise MeaFoliaError("invalid_response")
            raw_slot = data["slot"]
            if data["reason"] == "found":
                if not isinstance(raw_slot, dict):
                    raise MeaFoliaError("invalid_response")
                slot = TimeWindow(int(raw_slot["start_minute"]), int(raw_slot["end_minute"]))
            else:
                if raw_slot is not None:
                    raise MeaFoliaError("invalid_response")
                slot = None
            return SlotResult(module, version, slot, data["reason"], data["fee_minor"])
        except (KeyError, TypeError, ValueError):
            raise MeaFoliaError("invalid_response") from None
