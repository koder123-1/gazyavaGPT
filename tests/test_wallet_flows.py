"""Полные пути списаний и возвратов в обработчиках с реальным MemoryStore."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

import gamification
import handlers
import payments
from ai import AIError
from config import Settings
from i18n import LANGS, TR
from runtime import load_runtime
from store import MemoryStore


class WalletFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.settings = Settings(bot_token="123456:TESTTOKEN", owner_id=42, voice_enabled=False)
        self.store = MemoryStore()
        await self.store.ensure_user(42, "test", "Test")
        self.bot = SimpleNamespace(send_chat_action=AsyncMock())
        self.ai = SimpleNamespace(use_provider=AsyncMock(), reply=AsyncMock(return_value="Готовый ответ"))
        self.message = SimpleNamespace(
            text="объясни радугу", from_user=SimpleNamespace(id=42, username="test", first_name="Test"),
            chat=SimpleNamespace(id=42, type="private"), reply_to_message=None,
            reply=AsyncMock(return_value=SimpleNamespace(delete=AsyncMock())),
            answer=AsyncMock(), reply_photo=AsyncMock(),
        )

    async def ask(self, **kwargs):
        return await handlers.answer_with_ai(
            self.message, bot=self.bot, store=self.store, settings=self.settings,
            ai=self.ai, question=kwargs.pop("question", "объясни радугу"), **kwargs,
        )

    async def test_owner_and_regular_user_are_charged_the_same(self):
        await self.ask()
        self.assertEqual(await self.store.wallet_balance(42), 4999)
        await self.store.ensure_user(43, None, None)
        self.message.from_user.id = 43
        await self.ask()
        self.assertEqual(await self.store.wallet_balance(43), 4999)

    async def test_no_balance_means_no_provider_call(self):
        await self.store.add_balance(42, -5000)
        await self.ask()
        self.ai.reply.assert_not_awaited()
        self.assertIn("$0.00", self.message.reply.await_args.args[0])
        self.assertIn("$0.01", self.message.reply.await_args.args[0])

    async def test_greeting_does_not_cost_money(self):
        await self.ask(question="привет")
        self.ai.reply.assert_not_awaited()
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_timeout_and_ai_error_are_refunded(self):
        for error in (TimeoutError(), AIError("unavailable")):
            with self.subTest(error=type(error).__name__):
                self.ai.reply.side_effect = error
                await self.ask()
                self.assertEqual(await self.store.wallet_balance(42), 5000)
                self.assertEqual(await self.store.requests_total(42), 0)

    async def test_cancellation_refunds_reservation(self):
        self.ai.reply.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.ask()
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_delivery_and_debug_failures_are_refunded(self):
        error = TelegramForbiddenError(method=SendMessage(chat_id=42, text="test"), message="blocked")
        with patch.object(handlers, "deliver_answer", AsyncMock(side_effect=error)):
            with self.assertLogs("handlers", level="ERROR"):
                await self.ask()
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        with patch("handlers.debugmode.begin", AsyncMock(side_effect=ValueError("failed"))):
            with self.assertLogs("handlers", level="ERROR"):
                await self.ask()
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_document_delivery_failure_uses_same_refund_scope(self):
        delivery = AsyncMock(side_effect=ValueError("file conversion failed"))
        with self.assertLogs("handlers", level="ERROR"):
            await self.ask(deliver=False, delivery=delivery)
        delivery.assert_awaited_once()
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_image_success_costs_ten_cents(self):
        images = SimpleNamespace(configured=True, generate=AsyncMock(return_value=b"testimage"))
        await handlers.send_generated(self.message, images, self.settings, "ru", "кот", store=self.store)
        self.assertEqual(await self.store.wallet_balance(42), 4990)
        self.assertEqual(await self.store.images_total(42), 1)

    async def test_image_failure_or_cancellation_refunds(self):
        for error in (ValueError("failed"), asyncio.CancelledError()):
            images = SimpleNamespace(configured=True, generate=AsyncMock(side_effect=error))
            if isinstance(error, asyncio.CancelledError):
                with self.assertRaises(asyncio.CancelledError):
                    await handlers.send_generated(self.message, images, self.settings, "ru", "кот", store=self.store)
            else:
                with self.assertLogs("handlers", level="ERROR"):
                    await handlers.send_generated(self.message, images, self.settings, "ru", "кот", store=self.store)
            self.assertEqual(await self.store.wallet_balance(42), 5000)
            self.assertEqual(await self.store.images_total(42), 0)

    async def test_welcome_credit_does_not_grant_xp(self):
        self.assertEqual(await gamification.backfill_xp(self.store, 42), 0)
        self.assertEqual(await self.store.xp(42), 0)

    async def test_purchase_menus_and_terms_show_dollars_in_each_language(self):
        runtime = await load_runtime(self.store, self.settings)
        for lang in LANGS:
            with self.subTest(lang=lang):
                await self.store.set_lang(42, lang)
                menu, keyboard = await payments.render_buy(self.store, self.settings, 42)
                terms = payments.render_terms(self.settings, runtime, lang)
                self.assertIn("$50.00", menu)
                self.assertIn("$0.01", menu)
                self.assertIn("$0.10", terms)
                self.assertIn("$50.00", terms)
                self.assertIn("$", keyboard.inline_keyboard[0][0].text)
        for key in ("wallet.start", "wallet.help", "limit.exhausted", "pay.menu", "pay.terms"):
            self.assertEqual(set(TR[key]), set(LANGS))


if __name__ == "__main__":
    unittest.main()
