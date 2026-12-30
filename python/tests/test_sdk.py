"""Self-contained unit tests for the MeaFolia Python SDK (zero internal repo dependencies)."""
from email.message import Message
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

PKG_ROOT = Path(__file__).resolve().parents[1]
if str(PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(PKG_ROOT))

import meafolia  # noqa: E402
from meafolia import (  # noqa: E402
    MeaFoliaClient,
    MeaFoliaError,
    TimeWindow,
    find_common_slot,
)


class _FakeResp:
    def __init__(self, status, body, media="application/json", extra_headers=None):
        self.status = status
        self._body = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        msg = Message()
        msg["Content-Type"] = media
        for k, v in (extra_headers or {}).items():
            msg[k] = v
        self.headers = msg

    def read(self, n=-1):
        return self._body if n < 0 else self._body[:n]


def _make_fake_conn_factory(routes, *, run_limit=2, fail_runs_status=None, recorded_tunnels=None):
    state = {"runs": 0}

    class FakeConn:
        def __init__(self, host, port=None, timeout=5.0):
            self.host = host
            self.port = port
            self.timeout = timeout
            self.target_host = host
            self._resp = None

        def set_tunnel(self, host, port=None, headers=None):
            self.target_host = host
            if recorded_tunnels is not None:
                recorded_tunnels.append((self.host, self.port, host, port))

        def request(self, method, path, body=None, headers=None):
            key = (self.target_host, method, path)
            if key == ("api.meafolia.com", "POST", "/v1/public/runs"):
                if fail_runs_status == 503:
                    self._resp = _FakeResp(503, {"code": "unavailable", "retryable": True})
                    return
                state["runs"] += 1
                if state["runs"] > run_limit:
                    self._resp = _FakeResp(429, {"code": "rate_limited", "retryable": True}, extra_headers={"Retry-After": "60"})
                    return
                req = json.loads(body.decode("utf-8"))
                res = find_common_slot(req["input"]["windows"], req["input"]["duration_minutes"])
                self._resp = _FakeResp(200, res.to_dict())
                return
            hit = routes.get(key)
            if hit is None:
                self._resp = _FakeResp(404, {"code": "not_found", "retryable": False})
            else:
                self._resp = _FakeResp(*hit)

        def getresponse(self):
            return self._resp

        def close(self):
            pass

    return FakeConn


def _default_routes():
    return {
        ("meafolia.com", "GET", "/.well-known/api-catalog"): (
            200,
            {
                "linkset": [
                    {
                        "anchor": "https://api.meafolia.com/v1/public",
                        "service-desc": [{"href": "https://api.meafolia.com/openapi.json", "type": "application/json"}],
                    }
                ]
            },
            'application/linkset+json; profile="https://www.rfc-editor.org/info/rfc9727"',
        ),
        ("api.meafolia.com", "GET", "/openapi.json"): (
            200,
            {
                "servers": [{"url": "https://api.meafolia.com"}],
                "paths": {
                    "/v1/public/modules": {"get": {"operationId": "searchPublic", "security": []}},
                    "/v1/public/runs": {"post": {"operationId": "runPublic", "security": []}},
                },
            },
        ),
        ("api.meafolia.com", "GET", "/v1/public/modules?tag=scheduling"): (
            200,
            {
                "revision": 1,
                "modules": [
                    {
                        "module": "schedule.find_slots",
                        "version": "1.0.0",
                        "tag": "scheduling",
                        "publisher": "meafolia",
                        "operation": "runPublic",
                        "data_class": "minute_offsets_only",
                        "effect": "none",
                        "fee_minor": 0,
                    }
                ],
            },
        ),
    }


class PythonSDKTest(unittest.TestCase):
    def test_offline_compute_and_input_validation(self):
        self.assertEqual(meafolia.__version__, "0.1.1")
        w = [TimeWindow(540, 630), TimeWindow(570, 660)]
        r30 = find_common_slot(w, 30)
        self.assertEqual((r30.reason, r30.slot, r30.fee_minor), ("found", TimeWindow(570, 600), 0))
        r60 = find_common_slot(w, 60)
        self.assertEqual((r60.reason, r60.slot), ("found", TimeWindow(570, 630)))
        r61 = find_common_slot(w, 61)
        self.assertEqual((r61.reason, r61.slot), ("no_overlap", None))
        r_adj = find_common_slot([TimeWindow(540, 630), TimeWindow(630, 660)], 1)
        self.assertEqual((r_adj.reason, r_adj.slot), ("no_overlap", None))
        r_day = find_common_slot([TimeWindow(1439, 1440)] * 8, 1)
        self.assertEqual(r_day.slot, TimeWindow(1439, 1440))

        for bad_origin in ("http://api.meafolia.com", "https://api.meafolia.com/path", "file:///tmp"):
            with self.assertRaises(MeaFoliaError) as ctx:
                MeaFoliaClient(bad_origin)
            self.assertEqual(ctx.exception.code, "invalid_origin")

        for bad_args in (
            ([TimeWindow(540, 630)], 30),
            ([{"start_minute": 540, "end_minute": 630, "name": "pii"}, {"start_minute": 570, "end_minute": 660}], 30),
            (w, 0),
            (w, 241),
            (w, True),
        ):
            with self.assertRaises(MeaFoliaError) as ctx:
                find_common_slot(*bad_args)
            self.assertEqual(ctx.exception.code, "invalid_request")

    def test_split_origin_discovery_rate_limit_and_503(self):
        factory = _make_fake_conn_factory(_default_routes(), run_limit=2)
        with patch.dict(os.environ, {"HTTPS_PROXY": "", "https_proxy": ""}, clear=False):
            client = MeaFoliaClient("https://meafolia.com", connection_factory=factory)
            info = client.discover()
            self.assertEqual((info.module, info.version, info.fee_minor, client.api_origin),
                             ("schedule.find_slots", "1.0.0", 0, "https://api.meafolia.com"))
            w = [TimeWindow(540, 630), TimeWindow(570, 660)]
            self.assertEqual(client.find_slots(w, 30, verify_discovery=False).slot, TimeWindow(570, 600))
            self.assertEqual(client.find_slots(w, 61, verify_discovery=False).reason, "no_overlap")

            with self.assertRaises(MeaFoliaError) as ctx:
                client.find_slots(w, 30, verify_discovery=False)
            self.assertEqual((ctx.exception.code, ctx.exception.status, ctx.exception.retryable, ctx.exception.retry_after),
                             ("rate_limited", 429, True, 60))

        factory_503 = _make_fake_conn_factory(_default_routes(), fail_runs_status=503)
        with patch.dict(os.environ, {"HTTPS_PROXY": "", "https_proxy": ""}, clear=False):
            client_503 = MeaFoliaClient("https://meafolia.com", connection_factory=factory_503)
            with self.assertRaises(MeaFoliaError) as ctx503:
                client_503.find_slots([TimeWindow(540, 630), TimeWindow(570, 660)], 30)
            self.assertEqual((ctx503.exception.code, ctx503.exception.status, ctx503.exception.retryable),
                             ("unavailable", 503, True))

    def test_https_proxy_tunnel_and_no_proxy_bypass(self):
        tunnels = []
        factory = _make_fake_conn_factory(_default_routes(), recorded_tunnels=tunnels)
        with patch.dict(os.environ, {"HTTPS_PROXY": "http://proxy.example:3128", "NO_PROXY": ""}, clear=False):
            client = MeaFoliaClient("https://meafolia.com", connection_factory=factory)
            client.discover()
        self.assertTrue(len(tunnels) >= 3)
        self.assertEqual(tunnels[0], ("proxy.example", 3128, "meafolia.com", 443))
        self.assertEqual(tunnels[1], ("proxy.example", 3128, "api.meafolia.com", 443))

        tunnels_bypass = []
        factory2 = _make_fake_conn_factory(_default_routes(), recorded_tunnels=tunnels_bypass)
        with patch.dict(os.environ, {"HTTPS_PROXY": "http://proxy.example:3128", "NO_PROXY": ".meafolia.com"}, clear=False):
            client2 = MeaFoliaClient("https://meafolia.com", connection_factory=factory2)
            client2.discover()
        self.assertEqual(tunnels_bypass, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
