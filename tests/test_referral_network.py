"""Проверки границы доверия HTTP, отпечатков и Telegram initData."""

import hashlib
import hmac
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urlencode

from aiohttp import web
from aiohttp.test_utils import make_mocked_request

import miniapp
import refguard
from config import Settings


TOKEN = "123456:TESTTOKEN"


def signed(*, stamp="now", uid=42, extra_pairs=()):
    fields = {"user": json.dumps({"id": uid, "first_name": "Test"})}
    if stamp is not None:
        fields["auth_date"] = str(int(time.time()) if stamp == "now" else stamp)
    check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
    return urlencode([*fields.items(), *extra_pairs])


class AuthTests(unittest.TestCase):
    def test_missing_invalid_or_future_date_is_rejected(self):
        self.assertIsNotNone(miniapp.parse_init_data(TOKEN, signed()))
        for stamp in (None, "", 0, "garbage", int(time.time()) + 100, int(time.time()) - miniapp.AUTH_MAX_AGE - 5):
            with self.subTest(stamp=stamp):
                self.assertIsNone(miniapp.parse_init_data(TOKEN, signed(stamp=stamp)))

    def test_user_ids_and_duplicate_fields_are_rejected(self):
        for uid in (True, -1, 0, "42", 2**63):
            with self.subTest(uid=uid):
                self.assertIsNone(miniapp.parse_init_data(TOKEN, signed(uid=uid)))
        self.assertIsNone(miniapp.parse_init_data(TOKEN, signed(extra_pairs=(("auth_date", "0"),))))


class NetworkTests(unittest.TestCase):
    def test_no_trust_means_no_ip_even_with_forwarded_headers(self):
        request = make_mocked_request("POST", "/app/api/me", headers={"CF-Connecting-IP": "8.8.8.8", "X-Forwarded-For": "1.1.1.1", "X-Real-IP": "9.9.9.9"})
        settings = SimpleNamespace(referral_ip_header="")
        self.assertIsNone(refguard.client_ip(request, settings))
        settings.referral_ip_header = "x-forwarded-for"
        self.assertIsNone(refguard.client_ip(request, settings))

    def test_trusted_header_must_be_one_public_canonical_ip(self):
        settings = SimpleNamespace(referral_ip_header="cf-connecting-ip")
        for value in ("", "127.0.0.1", "10.0.0.2", "169.254.169.254", "::1", "ff02::1", "8.8.8.8, 1.1.1.1", "8.8.8.8:80", "fe80::1%eth0"):
            request = make_mocked_request("POST", "/app/api/me", headers={"CF-Connecting-IP": value})
            with self.subTest(value=value):
                self.assertIsNone(refguard.client_ip(request, settings))
        request = make_mocked_request("POST", "/", headers={"CF-Connecting-IP": "::ffff:8.8.8.8"})
        self.assertEqual(refguard.client_ip(request, settings), "8.8.8.8")
        request = make_mocked_request("POST", "/", headers=[("CF-Connecting-IP", "8.8.8.8"), ("CF-Connecting-IP", "1.1.1.1")])
        self.assertIsNone(refguard.client_ip(request, settings))

    def test_fingerprint_is_keyed_and_ip_versions_are_normalized(self):
        one = refguard.fingerprint("8.8.8.8", TOKEN)
        self.assertEqual(len(one), 64)
        self.assertEqual(one, refguard.fingerprint("::ffff:8.8.8.8", TOKEN))
        self.assertNotEqual(one, refguard.fingerprint("8.8.8.8", "another-token"))
        self.assertNotIn("8.8.8.8", one)


class ProbeTests(unittest.IsolatedAsyncioTestCase):
    async def test_unauthenticated_and_banned_accounts_never_reach_ip_observation(self):
        store = SimpleNamespace(is_banned=AsyncMock(return_value=True))
        app = {"miniapp_settings": Settings(bot_token=TOKEN), "miniapp_store": store}
        request = SimpleNamespace(app=app, json=AsyncMock(return_value={"init_data": signed()}), headers={})
        data, response = await miniapp._auth(request)
        self.assertIsNone(data)
        self.assertEqual(response.status, 403)
        self.assertEqual(json.loads(response.text)["error"], "banned")
        store.is_banned.reset_mock()
        request.json.return_value = {"init_data": "invalid"}
        data, response = await miniapp._auth(request)
        self.assertIsNone(data)
        self.assertEqual(response.status, 401)
        store.is_banned.assert_not_awaited()

    async def test_probe_is_secret_protected_and_never_discloses_address(self):
        app = web.Application()
        app["miniapp_settings"] = Settings(bot_token=TOKEN)
        request = make_mocked_request("POST", "/app/api/referral-network-check", app=app, headers={"CF-Connecting-IP": "8.8.8.8"})
        with self.assertRaises(web.HTTPNotFound):
            await refguard.probe(request)
        token = refguard.probe_token(TOKEN, int(time.time()))
        request = make_mocked_request("POST", "/app/api/referral-network-check", app=app, headers={"CF-Connecting-IP": "8.8.8.8", refguard.PROBE_HEADER: token})
        response = await refguard.probe(request)
        self.assertEqual(json.loads(response.text)["fingerprint"], refguard.fingerprint("8.8.8.8", TOKEN))
        self.assertNotIn("8.8.8.8", response.text)
        request = make_mocked_request("POST", "/", app=app, headers={refguard.PROBE_HEADER: refguard.probe_token(TOKEN, int(time.time()) - 120)})
        with self.assertRaises(web.HTTPNotFound):
            await refguard.probe(request)

    async def test_untrusted_request_does_not_record_or_release_bonus(self):
        store = SimpleNamespace(referral_guard_summary=AsyncMock(return_value={"pending": 1}), record_referral_network=AsyncMock(), settle_referrals=AsyncMock())
        app = web.Application()
        app["miniapp_settings"] = Settings(bot_token=TOKEN)
        app["miniapp_store"] = store
        request = make_mocked_request("POST", "/app/api/me", app=app, headers={"CF-Connecting-IP": "8.8.8.8"})
        result = await refguard.observe(request, 42)
        self.assertTrue(result["check_required"])
        store.record_referral_network.assert_not_awaited()
        store.settle_referrals.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
