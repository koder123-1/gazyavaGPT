"""Деньги, миграция остатков и конкурирующие списания без реальных API."""

import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from billing import IMAGE_COST_CENTS, INITIAL_BALANCE_CENTS, TEXT_COST_CENTS, format_usd, parse_usd
from formatting import humanize_answer
from store import MemoryStore


class MoneyTests(unittest.TestCase):
    def test_amounts_have_exact_cent_precision(self):
        for raw, value in (("50", 5000), ("$0.01", 1), (" 5,25 ", 525), ("-2.5", -250), ("+1.00", 100)):
            with self.subTest(raw=raw):
                self.assertEqual(parse_usd(raw), value)
        for raw in ("NaN", "Infinity", "1e3", "0.001", "-0.001", "1,000.00", "999999999999", "", None, True):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_usd(raw)
        self.assertEqual(format_usd(5000), "$50.00")
        self.assertEqual(format_usd(1), "$0.01")
        self.assertEqual(format_usd(-250), "-$2.50")

    def test_currency_survives_math_cleaning(self):
        text = "Баланс: $50.00. Ответ: $0.01, картинка: $0.10."
        self.assertEqual(humanize_answer(text), text)
        self.assertEqual(humanize_answer("Возврат -$2.50 и $10.00"), "Возврат -$2.50 и $10.00")
        self.assertEqual(humanize_answer("$x^2 + 1$"), "x² + 1")


class WalletTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = MemoryStore()
        await self.store.ensure_user(42, "test", "Test")

    async def test_new_grant_is_not_repeated_by_start_or_registration(self):
        self.assertEqual(await self.store.wallet_balance(42), INITIAL_BALANCE_CENTS)
        await self.store.try_consume(42)
        for _ in range(3):
            await self.store.ensure_user(42, "newname", "Test")
        with self.assertLogs("store", level="WARNING"):
            await self.store.start()
            await self.store.start()
        self.assertEqual(await self.store.wallet_balance(42), INITIAL_BALANCE_CENTS - TEXT_COST_CENTS)

    async def test_existing_paid_and_image_credits_are_migrated_once(self):
        self.store._users[99] = {"bonus_requests": 123, "banned": False}
        self.store._image_credits[99] = 4
        await self.store.ensure_user(99, None, None)
        self.assertEqual(await self.store.wallet_balance(99), 5163)
        await self.store.try_consume(99)
        await self.store.ensure_user(99, None, None)
        self.assertEqual(await self.store.wallet_balance(99), 5162)

    async def test_atomic_last_cent_has_one_winner_and_never_overdraws(self):
        await self.store.add_balance(42, -(INITIAL_BALANCE_CENTS - 1))
        receipts = await asyncio.gather(*(self.store.try_consume(42, 0) for _ in range(30)))
        self.assertEqual(len([r for r in receipts if r]), 1)
        self.assertEqual(await self.store.wallet_balance(42), 0)
        self.assertEqual(await self.store.requests_total(42), 1)

    async def test_old_daily_limit_does_not_limit_credit_spending(self):
        for _ in range(35):
            self.assertIsNotNone(await self.store.try_consume(42, daily_limit=1))
        self.assertEqual(await self.store.wallet_balance(42), 4965)

    async def test_text_and_image_share_the_same_balance(self):
        text = await self.store.try_consume(42)
        image = await self.store.spend_image(42)
        snapshot = await self.store.wallet_snapshot(42)
        self.assertEqual(snapshot["balance_cents"], 4989)
        self.assertEqual(snapshot["spent_cents"], 11)
        self.assertEqual(snapshot["spent_today_cents"], 11)
        self.assertEqual(await self.store.requests_total(42), 1)
        self.assertEqual(await self.store.images_total(42), 1)
        await self.store.refund_image(42, image)
        await self.store.refund_consume(42, text)
        self.assertEqual((await self.store.wallet_snapshot(42))["spent_cents"], 0)
        self.assertEqual(await self.store.images_total(42), 0)

    async def test_refund_is_idempotent_and_user_bound(self):
        receipt = await self.store.try_consume(42)
        await self.store.refund_consume(99, receipt)
        self.assertEqual(await self.store.wallet_balance(42), 4999)
        await asyncio.gather(*(self.store.refund_consume(42, receipt) for _ in range(20)))
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertEqual(await self.store.requests_total(42), 0)
        await self.store.refund_consume(42, "forged")
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_refund_after_midnight_uses_original_day(self):
        old_day = datetime.now(UTC).date() - timedelta(days=1)
        with patch("wallet._day", return_value=old_day):
            receipt = await self.store.try_consume(42)
        current = await self.store.try_consume(42)
        await self.store.refund_consume(42, receipt)
        self.assertEqual(self.store._used_today(42), 1)
        self.assertEqual((await self.store.wallet_snapshot(42))["spent_today_cents"], 1)
        await self.store.refund_consume(42, current)
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_small_balance_cannot_buy_image_but_can_buy_text(self):
        await self.store.add_balance(42, -4995)
        self.assertIsNone(await self.store.spend_image(42))
        self.assertEqual(await self.store.wallet_balance(42), 5)
        self.assertIsNotNone(await self.store.try_consume(42))
        self.assertEqual(await self.store.wallet_balance(42), 4)

    async def test_bonus_is_once_even_with_concurrent_claims(self):
        awards = await asyncio.gather(*(self.store.daily_bonus(42) for _ in range(15)))
        self.assertEqual(sum(result["claimed"] for result in awards), 1)
        self.assertEqual(await self.store.wallet_balance(42), 5003)
        await self.store.add_bonus(42, 20)
        await self.store.add_image_credits(42, 2)
        self.assertEqual(await self.store.wallet_balance(42), 5043)

    async def test_promo_award_and_duplicate_redemption(self):
        await self.store.create_promo("BONUS", 100, 2, 100, None)
        awards = await asyncio.gather(*(self.store.redeem_promo("bonus", 42) for _ in range(12)))
        self.assertEqual(sum(result["status"] == "ok" for result in awards), 1)
        self.assertEqual(await self.store.wallet_balance(42), 5120)

    async def test_referral_claim_and_both_rewards_are_once(self):
        await self.store.ensure_user(43, None, None)
        results = await asyncio.gather(*(self.store.claim_referral(42, 43, reward_cents=5, invited_cents=3) for _ in range(15)))
        self.assertEqual(sum(results), 1)
        self.assertEqual(await self.store.wallet_balance(42), 5005)
        self.assertEqual(await self.store.wallet_balance(43), 5003)

    async def test_purchase_and_refund_are_each_applied_once(self):
        results = await asyncio.gather(*(self.store.record_payment(42, 300, 50, "same-charge") for _ in range(12)))
        self.assertEqual(sum(results), 1)
        self.assertEqual(await self.store.wallet_balance(42), 5300)
        refunds = await asyncio.gather(*(self.store.mark_payment_refunded(1) for _ in range(12)))
        self.assertEqual(sum(bool(item) for item in refunds), 1)
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertFalse(await self.store.record_payment(42, 300, 50, "same-charge"))

    async def test_model_payments_do_not_add_or_deduct_balance(self):
        await self.store.record_payment(42, 0, 50, "model-charge", kind="model", model="test-model")
        await self.store.mark_payment_refunded(1)
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_purchase_refund_during_failed_generation_does_not_recreate_credit(self):
        await self.store.add_balance(42, -5000)
        await self.store.record_payment(42, 10, 1, "image-credit")
        image = await self.store.spend_image(42)
        self.assertEqual(await self.store.wallet_balance(42), 0)
        refund = await self.store.mark_payment_refunded(1)
        self.assertEqual(refund["balance_cents"], -10)
        self.assertIsNone(await self.store.try_consume(42))
        await self.store.refund_image(42, image)
        self.assertEqual(await self.store.wallet_balance(42), 0)
        await self.store.refund_image(42, image)
        self.assertEqual(await self.store.wallet_balance(42), 0)

    async def test_future_grants_first_cover_reversed_spent_credit(self):
        await self.store.add_balance(42, -5000)
        await self.store.record_payment(42, 10, 1, "spent-credit")
        await self.store.spend_image(42)
        await self.store.mark_payment_refunded(1)
        await self.store.add_balance(42, 7)
        self.assertEqual(await self.store.wallet_balance(42), -3)
        await self.store.daily_bonus(42)
        self.assertEqual(await self.store.wallet_balance(42), 0)
        await self.store.add_balance(42, 1)
        self.assertIsNotNone(await self.store.try_consume(42))
        self.assertEqual(await self.store.wallet_balance(42), 0)

    async def test_bulk_credit_uses_cents_and_skips_banned_users(self):
        await self.store.ensure_user(43, None, None)
        await self.store.ensure_user(44, None, None)
        await self.store.set_banned(44, True)
        self.assertEqual(await self.store.add_bonus_all(25), 2)
        self.assertEqual(await self.store.wallet_balance(42), 5025)
        self.assertEqual(await self.store.wallet_balance(43), 5025)
        self.assertEqual(await self.store.wallet_balance(44), 5000)


if __name__ == "__main__":
    unittest.main()
