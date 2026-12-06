"""Mini App wallet API regressions using real storage and mocked Telegram calls.

Run from the repository root with:
    python -m unittest discover -s tests -p test_miniapp_wallet.py
"""

import hashlib
import hmac
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlencode

import miniapp
import models as model_catalog
from config import Settings
from i18n import t
from store import MemoryStore


class Request:
    def __init__(self, app, body):
        self.app = app
        self.body = body
        self.headers = {}

    async def json(self):
        return self.body


class MiniappWalletChecks(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.settings = Settings(
            bot_token="123456:OFFLINE", owner_id=42, required_channel="",
            star_packages=((30, 3), (100, 10)), star_rate=2, daily_limit=0,
        )
        self.store = MemoryStore()
        await self.store.ensure_user(42, "offline", "Offline")
        self.bot = SimpleNamespace(
            create_invoice_link=AsyncMock(return_value="https://example.invalid/invoice"),
            refund_star_payment=AsyncMock(return_value=True), send_message=AsyncMock(),
        )
        self.app = {
            "miniapp_settings": self.settings, "miniapp_store": self.store,
            "miniapp_bot": self.bot,
        }
        self.addCleanup(miniapp.set_bot_username, miniapp._bot_username_value)
        miniapp.set_bot_username("offline_test_bot")

    def init_data_for(self, user_id):
        fields = {
            "auth_date": str(int(time.time())),
            "user": json.dumps({"id": user_id, "username": "offline", "first_name": "Offline"}),
        }
        secret = hmac.new(b"WebAppData", self.settings.bot_token.encode(), hashlib.sha256).digest()
        check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
        fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        return urlencode(fields)

    async def call(self, handler, *, as_user=42, expected_status=200, **body):
        response = await handler(Request(self.app, {"init_data": self.init_data_for(as_user), **body}))
        self.assertEqual(response.status, expected_status, response.text)
        return json.loads(response.text)

    async def test_me_uses_wallet_for_owner_and_preserves_referral_link(self):
        await self.store.try_consume(42, 0)
        await self.store.spend_image(42, 0)
        data = await self.call(miniapp.api_me)
        self.assertTrue(data["is_admin"])
        self.assertNotIn("unlimited", data)
        self.assertNotIn("remaining", data)
        self.assertEqual(data["wallet"], {
            "balance_cents": 4989, "spent_cents": 11, "spent_today_cents": 11,
            "initial_cents": 5000, "text_cost_cents": 1, "image_cost_cents": 10,
        })
        self.assertEqual(data["invite_link"], "https://t.me/offline_test_bot?start=ref_42")
        self.assertTrue(callable(miniapp._bot_username))

    async def test_bonus_returns_updated_wallet_and_only_grants_once(self):
        first = await self.call(miniapp.api_bonus)
        second = await self.call(miniapp.api_bonus)
        self.assertTrue(first["claimed"])
        self.assertFalse(second["claimed"])
        self.assertEqual(first["wallet"]["balance_cents"], 5000 + first["amount_cents"])
        self.assertEqual(second["wallet"], first["wallet"])

    async def test_mixed_legacy_promo_becomes_one_wallet_credit(self):
        await self.store.create_promo("TEST123", 3, 2, 2, None, 42)
        data = await self.call(miniapp.api_promo, code="test123")
        self.assertEqual(data["credit_cents"], 23)
        self.assertEqual(data["wallet"]["balance_cents"], 5023)
        repeated = await self.call(miniapp.api_promo, code="TEST123")
        self.assertEqual(repeated["status"], "used")
        self.assertEqual(repeated["credit_cents"], 0)
        self.assertEqual(repeated["wallet"]["balance_cents"], 5023)

    async def test_buy_preserves_payload_units_with_explicit_credit(self):
        data = await self.call(miniapp.api_buy)
        self.assertEqual(data["packages"][0], {"requests": 30, "credit_cents": 30, "stars": 3})
        self.assertEqual(data["credit_cents_per_star"], 2)
        self.assertEqual(data["wallet"]["balance_cents"], 5000)

    async def test_invoice_currency_and_payload_for_all_languages(self):
        for lang in ("ru", "uk", "be", "en"):
            with self.subTest(lang=lang):
                await self.store.set_lang(42, lang)
                data = await self.call(miniapp.api_invoice, requests=30, stars=3)
                self.assertEqual(data["credit_cents"], 30)
                self.assertEqual(data["wallet"]["balance_cents"], 5000)
                args = self.bot.create_invoice_link.await_args.kwargs
                self.assertEqual(args["payload"], "buy:30:3")
                self.assertIn("$0.30", args["title"])
                self.assertIn("$0.01", args["description"])
                self.assertIn("$0.10", args["description"])
                self.assertEqual(args["prices"][0].label, "$0.30")

    async def test_model_invoice_describes_paid_answers_for_all_languages(self):
        item = next(item for item in model_catalog.CATALOG if item.stars > 0)
        for lang in ("ru", "uk", "be", "en"):
            with self.subTest(lang=lang):
                await self.store.set_lang(42, lang)
                data = await self.call(miniapp.api_invoice, model=item.id)
                self.assertEqual(data["wallet"]["balance_cents"], 5000)
                args = self.bot.create_invoice_link.await_args.kwargs
                self.assertEqual(args["payload"], f"model:{item.id}:{item.stars}")
                self.assertLessEqual(len(args["title"]), 32)
                self.assertEqual(args["description"], t(
                    lang, "pay.model_desc", model=item.title, stars=item.stars, cost="$0.01",
                ))
                self.assertIn("$0.01", args["description"])
                self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_manual_grant_and_bulk_grant_use_exact_dollars(self):
        await self.store.ensure_user(99, "target", "Target")
        data = await self.call(miniapp.api_admin, op="user.balance", id=99, amount="1.25")
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["wallet"]["balance_cents"], 5125)
        self.assertEqual(data["card"]["user"]["wallet"]["balance_cents"], 5125)
        invalid = await self.call(miniapp.api_admin, op="user.balance", id=99, amount="1.001")
        self.assertFalse(invalid["ok"])
        self.assertEqual(await self.store.wallet_balance(99), 5125)
        bulk = await self.call(miniapp.api_admin, op="giftall", amount="0.05")
        self.assertTrue(bulk["ok"], bulk)
        self.assertEqual(bulk["credit_cents"], 5)
        self.assertEqual(await self.store.wallet_balance(99), 5130)
        self.assertEqual(await self.store.wallet_balance(42), 5005)

    async def test_legacy_grants_convert_count_using_original_units(self):
        await self.store.ensure_user(99, "target", "Target")
        balance = 5000
        for op, count, credit in (
            ("user.bonus", 5, 5), ("user.images", 5, 50),
            ("user.bonus", "5", 5), ("user.images", "5", 50),
        ):
            with self.subTest(op=op, count=count):
                data = await self.call(miniapp.api_admin, op=op, id=99, count=count)
                self.assertTrue(data["ok"], data)
                balance += credit
                self.assertEqual(data["wallet"]["balance_cents"], balance)
        data = await self.call(miniapp.api_admin, op="giftall", count=5)
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["credit_cents"], 5)
        self.assertEqual(await self.store.wallet_balance(99), balance + 5)
        self.assertEqual(await self.store.wallet_balance(42), 5005)

    async def test_amount_is_dollars_even_with_legacy_operation_names(self):
        await self.store.ensure_user(99, "target", "Target")
        balance = 5000
        for op in ("user.balance", "user.bonus", "user.images"):
            with self.subTest(op=op):
                data = await self.call(miniapp.api_admin, op=op, id=99, amount="1.25", count=999)
                self.assertTrue(data["ok"], data)
                balance += 125
                self.assertEqual(data["wallet"]["balance_cents"], balance)

    async def test_legacy_grants_reject_fractional_counts_and_booleans(self):
        await self.store.ensure_user(99, "target", "Target")
        for op in ("user.bonus", "user.images", "giftall"):
            for count in (True, 1.5, "1.5", "NaN", -1, 0):
                with self.subTest(op=op, count=count):
                    data = await self.call(miniapp.api_admin, op=op, id=99, count=count)
                    self.assertFalse(data["ok"], data)
        data = await self.call(miniapp.api_admin, op="user.balance", id=99, count="5")
        self.assertFalse(data["ok"], data)
        self.assertEqual(await self.store.wallet_balance(99), 5000)
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_grants_enforce_bot_self_and_seniority_rules(self):
        for user_id, role in ((43, "admin"), (44, "admin"), (45, "head_admin"), (46, "head_admin")):
            await self.store.ensure_user(user_id, None, None)
            await self.store.set_role(user_id, role, 42)
        self.settings.admin_ids = frozenset({48})
        await self.store.ensure_user(48, None, None)
        for op, amount in (
            ("user.balance", {"amount": "1.00"}),
            ("user.bonus", {"count": 100}),
            ("user.images", {"count": 10}),
        ):
            for actor, target in ((43, 43), (43, 44), (43, 45), (43, 42), (43, 48),
                                  (45, 45), (45, 46), (45, 42)):
                with self.subTest(op=op, actor=actor, target=target):
                    data = await self.call(miniapp.api_admin, as_user=actor, op=op, id=target, **amount)
                    self.assertFalse(data["ok"], data)
                    self.assertEqual(await self.store.wallet_balance(target), 5000)
        allowed = await self.call(miniapp.api_admin, as_user=45, op="user.balance", id=43, amount="0.01")
        self.assertTrue(allowed["ok"], allowed)
        self.assertEqual(allowed["wallet"]["balance_cents"], 5001)
        owner = await self.call(miniapp.api_admin, op="user.balance", id=42, amount="0.01")
        self.assertTrue(owner["ok"], owner)
        self.assertEqual(owner["wallet"]["balance_cents"], 5001)

    async def test_non_admin_cannot_grant_balance(self):
        await self.store.ensure_user(43, None, None)
        await self.store.set_role(43, "support", 42)
        await self.call(miniapp.api_admin, as_user=43, expected_status=403,
                        op="user.balance", id=42, amount="1.00")
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_admin_promo_accepts_dollars(self):
        data = await self.call(miniapp.api_admin, op="promo.create", code="USD123", amount="1.25")
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["items"][0]["credit_cents"], 125)
        redeemed = await self.call(miniapp.api_promo, code="USD123")
        self.assertEqual(redeemed["wallet"]["balance_cents"], 5125)

    async def test_settings_hide_quotas_and_roundtrip_dollars(self):
        data = await self.call(miniapp.api_admin, op="settings")
        fields = {item["key"]: item for item in data["settings"]["items"]}
        self.assertNotIn("daily_limit", fields)
        self.assertNotIn("image_daily_limit", fields)
        self.assertEqual(fields["star_rate"]["value"], "$0.02")
        self.assertEqual(await miniapp._validate_setting("star_rate", "$0.03"), ("3", ""))
        self.assertEqual(await miniapp._validate_setting("star_packages", "$1.25:4,$3.50:10"), ("125:4,350:10", ""))
        self.assertTrue((await miniapp._validate_setting("star_rate", "$0.001"))[1])

    async def test_refund_debits_once_through_atomic_storage_method(self):
        self.assertTrue(await self.store.record_payment(42, 125, 4, "offline-charge"))
        self.assertFalse(await self.store.record_payment(42, 125, 4, "offline-charge"))
        self.assertEqual((await self.store.get_payment(1))["credit_cents"], 125)
        self.assertEqual(await self.store.wallet_balance(42), 5125)
        data = await self.call(miniapp.api_admin, op="payment.refund", id=1)
        self.assertTrue(data["ok"], data)
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertEqual(data["wallet"]["balance_cents"], 5000)
        self.assertEqual(data["items"][0]["credit_cents"], 125)
        self.assertIn("$1.25", self.bot.send_message.await_args.args[1])
        self.assertIn("$50.00", self.bot.send_message.await_args.args[1])
        repeated = await self.call(miniapp.api_admin, op="payment.refund", id=1)
        self.assertFalse(repeated["ok"])
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.bot.refund_star_payment.assert_awaited_once()

    async def test_payment_displays_and_refund_use_persisted_credit_cents(self):
        await self.store.record_payment(42, 125, 4, "offline-charge")
        # A later conversion must not change the amount that was actually sold.
        with patch("miniapp.REQUEST_CREDIT_CENTS", 100):
            data = await self.call(miniapp.api_admin, op="payments")
            self.assertEqual(data["items"][0]["credit_cents"], 125)
            self.assertEqual(data["stats"]["credit_cents"], 125)
            refunded = await self.call(miniapp.api_admin, op="payment.refund", id=1)
        self.assertTrue(refunded["ok"], refunded)
        self.assertEqual(refunded["wallet"]["balance_cents"], 5000)
        self.assertIn("$1.25", self.bot.send_message.await_args.args[1])

    async def test_payment_total_includes_older_credits_and_excludes_refunds(self):
        for index in range(35):
            await self.store.record_payment(42, 5, 1, f"credit-{index}")
        await self.store.record_payment(42, 365, 10, "subscription", kind="sub")
        await self.store.record_payment(42, 0, 5, "model", kind="model", model="test")
        await self.store.mark_payment_refunded(1)
        with patch("miniapp.REQUEST_CREDIT_CENTS", 100):
            data = await self.call(miniapp.api_admin, op="payments")
        self.assertEqual(len(data["items"]), 30)
        self.assertEqual(data["stats"]["credit_cents"], 170)

    async def test_refund_never_calls_a_second_balance_mutation(self):
        payment = {"id": 1, "user_id": 42, "requests": 999, "credit_cents": 125, "stars": 4,
                   "charge_id": "fake", "kind": "requests", "refunded_at": None}
        fake = SimpleNamespace(
            get_payment=AsyncMock(return_value=payment),
            mark_payment_refunded=AsyncMock(return_value={**payment, "balance_cents": 4875}),
            add_bonus=AsyncMock(side_effect=AssertionError("double debit")),
            add_balance=AsyncMock(side_effect=AssertionError("double debit")),
        )
        done, message = await miniapp._do_refund(self.bot, fake, 1)
        self.assertTrue(done, message)
        fake.add_bonus.assert_not_awaited()
        fake.add_balance.assert_not_awaited()
        self.assertIn("$48.75", self.bot.send_message.await_args.args[1])
        self.assertIn("$1.25", self.bot.send_message.await_args.args[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
