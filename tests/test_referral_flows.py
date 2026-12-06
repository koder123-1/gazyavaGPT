"""Реферальные $25 через бот → проверенный кабинет → атомарный кошелёк."""

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.types import Chat, Message, User
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

import growth
import referral_admin
import refguard
from config import Settings
from store import MemoryStore


class ReferralFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = MemoryStore()
        self.settings = Settings(bot_token="123456:TESTTOKEN", owner_id=42, base_url="https://example.com", invite_reward=2500)
        self.settings.referral_ip_header = "cf-connecting-ip"
        self.bot = SimpleNamespace(send_message=AsyncMock())
        for uid in (42, 43, 44):
            await self.store.ensure_user(uid, None, "Test")

    async def visit(self, uid, ip):
        app = web.Application()
        app["miniapp_store"] = self.store
        app["miniapp_settings"] = self.settings
        app["miniapp_bot"] = self.bot
        request = make_mocked_request("POST", "/app/api/me", app=app, headers={"CF-Connecting-IP": ip})
        return await refguard.observe(request, uid)

    async def test_start_queues_once_and_distinct_verified_networks_credit_25_dollars(self):
        self.assertFalse(await growth.accept_referral(self.bot, self.store, self.settings, 43, 42))
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertEqual(await self.store.referral_count(42), 0)
        initial_messages = self.bot.send_message.await_count
        await growth.accept_referral(self.bot, self.store, self.settings, 43, 42)
        self.assertEqual(self.bot.send_message.await_count, initial_messages)
        await self.visit(42, "8.8.8.8")
        await self.visit(43, "1.1.1.1")
        self.assertEqual(await self.store.wallet_balance(42), 7500)
        self.assertEqual(await self.store.wallet_balance(43), 5003)
        self.assertEqual(await self.store.referral_count(42), 1)
        self.assertTrue(any("$25.00" in str(call.args) for call in self.bot.send_message.await_args_list))
        await self.visit(43, "1.1.1.1")
        await growth.accept_referral(self.bot, self.store, self.settings, 43, 42)
        self.assertEqual(await self.store.wallet_balance(42), 7500)

    async def test_shared_network_warns_and_holds_without_banning(self):
        await growth.accept_referral(self.bot, self.store, self.settings, 43, 42)
        await self.visit(42, "8.8.8.8")
        with patch("growth.alerts.notify", AsyncMock(return_value=True)) as alert:
            result = await self.visit(43, "8.8.8.8")
        self.assertTrue(result["warning"])
        self.assertEqual(result["network_accounts"], 2)
        self.assertEqual((await self.store.referral_guard_summary(42))["review"], 1)
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertFalse(await self.store.is_banned(43))
        alert.assert_awaited_once()

    async def test_admin_can_resolve_shared_network_bonus_once(self):
        await growth.accept_referral(self.bot, self.store, self.settings, 43, 42)
        await self.visit(42, "8.8.8.8")
        await self.visit(43, "8.8.8.8")
        message = Message(message_id=1, date=datetime.now(UTC), chat=Chat(id=42, type="private"))
        call = SimpleNamespace(from_user=User(id=42, is_bot=False, first_name="Owner"), message=message,
                               data="refguard:approve:43", answer=AsyncMock())
        with patch.object(Message, "edit_reply_markup", AsyncMock()):
            await referral_admin.review(call, self.bot, self.settings, self.store)
            await referral_admin.review(call, self.bot, self.settings, self.store)
        self.assertEqual(await self.store.wallet_balance(42), 7500)
        self.assertEqual(await self.store.wallet_balance(43), 5003)

    async def test_non_admin_cannot_approve_a_held_bonus(self):
        message = Message(message_id=1, date=datetime.now(UTC), chat=Chat(id=44, type="private"))
        call = SimpleNamespace(from_user=User(id=44, is_bot=False, first_name="User"), message=message,
                               data="refguard:approve:43", answer=AsyncMock())
        with patch.object(self.store, "review_referral", AsyncMock()) as review:
            await referral_admin.review(call, self.bot, self.settings, self.store)
            review.assert_not_awaited()
        self.assertTrue(call.answer.await_args.kwargs["show_alert"])

    async def test_pending_invitation_survives_subscription_gate_once(self):
        await growth.remember_pending(self.store, 43, 42)
        await growth.remember_pending(self.store, 43, 44)
        user = SimpleNamespace(id=43, first_name="Friend", username=None)
        self.assertFalse(await growth.process_pending(self.bot, self.store, self.settings, user))
        self.assertIsNone(await self.store.get_setting(growth.pending_key(43)))
        self.assertEqual((await self.store.referral_guard_summary(42))["pending"], 1)
        self.assertEqual((await self.store.referral_guard_summary(44))["pending"], 0)
        await self.visit(42, "8.8.8.8")
        await self.visit(43, "1.1.1.1")
        self.assertEqual(await self.store.wallet_balance(42), 7500)


if __name__ == "__main__":
    unittest.main()
