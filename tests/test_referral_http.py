"""Проверенный initData и адрес ingress связываются только в HTTP-кабинете."""

import hashlib
import hmac
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urlencode

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import miniapp
from config import Settings
from store import MemoryStore

TOKEN = "123456:TESTTOKEN"


def init_data(uid):
    fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": uid, "first_name": "Test"})}
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


class ReferralHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = MemoryStore()
        self.settings = Settings(bot_token=TOKEN, required_channel="", invite_reward=2500, referral_ip_header="cf-connecting-ip")
        self.bot = SimpleNamespace(send_message=AsyncMock())
        for uid in (42, 43):
            await self.store.ensure_user(uid, None, "Test")
        app = web.Application()
        miniapp.setup(app, self.settings, self.store, self.bot)
        self.client = TestClient(TestServer(app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def test_http_verified_visits_credit_one_reward_and_refresh_wallet(self):
        await self.store.queue_referral(42, 43)
        for uid, address in ((42, "8.8.8.8"), (43, "1.1.1.1")):
            response = await self.client.post("/app/api/me", json={"init_data": init_data(uid)}, headers={"CF-Connecting-IP": address})
            self.assertEqual(response.status, 200, await response.text())
            data = await response.json()
            self.assertEqual(data["referral"]["reward_cents"], 2500)
        self.assertEqual(data["wallet"]["balance_cents"], 5003)
        self.assertEqual(await self.store.wallet_balance(42), 7500)

    async def test_json_and_xff_cannot_supply_or_override_ip(self):
        response = await self.client.post("/app/api/me", json={"init_data": init_data(42), "ip": "8.8.8.8"}, headers={"X-Forwarded-For": "8.8.8.8"})
        self.assertEqual(response.status, 200)
        self.assertTrue((await response.json())["referral"]["check_required"])
        self.assertEqual(self.store._referral_networks, {})

    async def test_invalid_initdata_cannot_record_an_ip(self):
        response = await self.client.post("/app/api/me", json={"init_data": "invalid"}, headers={"CF-Connecting-IP": "8.8.8.8"})
        self.assertEqual(response.status, 401)
        self.assertEqual(self.store._referral_networks, {})

    async def test_same_ip_gives_warning_and_keeps_ordinary_access(self):
        await self.store.queue_referral(42, 43)
        for uid in (42, 43):
            response = await self.client.post("/app/api/me", json={"init_data": init_data(uid)}, headers={"CF-Connecting-IP": "8.8.8.8"})
            self.assertEqual(response.status, 200)
            data = await response.json()
        self.assertTrue(data["referral"]["warning"])
        self.assertEqual(data["referral"]["network_accounts"], 2)
        self.assertEqual(data["wallet"]["balance_cents"], 5000)
        self.assertFalse(await self.store.is_banned(43))


if __name__ == "__main__":
    unittest.main()
