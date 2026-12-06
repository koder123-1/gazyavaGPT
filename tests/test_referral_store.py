"""Referral money stays held until both trusted observations and review checks pass."""

import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from billing import INITIAL_BALANCE_CENTS, MAX_BALANCE_CENTS
from referralstore import MAX_USER_ID, NETWORK_RETENTION, PURGE_LIMIT, REFERRAL_TTL
from store import MemoryStore


REF_NETWORK = "a" * 64
INV_NETWORK = "b" * 64
OTHER_NETWORK = "c" * 64
BASE_TIME = datetime(2026, 12, 6, 12, tzinfo=UTC)


class ReferralStoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = MemoryStore()
        for uid in (42, 43, 44, 45):
            await self.store.ensure_user(uid, f"user{uid}", f"User {uid}")
            self.store._users[uid]["created_at"] = BASE_TIME
        self.clock = patch("referralstore._now", return_value=BASE_TIME)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)

    async def verify_pair(self, invited_id=43):
        await self.store.record_referral_network(42, REF_NETWORK)
        await self.store.record_referral_network(invited_id, INV_NETWORK)

    async def hold_pair(self):
        await self.store.queue_referral(42, 43)
        await self.store.record_referral_network(42, REF_NETWORK)
        await self.store.record_referral_network(43, REF_NETWORK)
        self.assertEqual(await self.store.settle_referrals(43), [])
        self.assertEqual(self.store._referrals[43]["status"], "review")

    async def test_queue_requires_both_network_checks_and_awards_exact_cents_once(self):
        self.assertEqual(await self.store.queue_referral(42, 43), {"status": "pending", "created": True})
        self.assertEqual(await self.store.wallet_balance(42), INITIAL_BALANCE_CENTS)
        self.assertEqual(await self.store.wallet_balance(43), INITIAL_BALANCE_CENTS)
        self.assertEqual(await self.store.referral_count(42), 0)
        self.assertEqual(await self.store.referral_top(), [])
        self.assertEqual(await self.store.settle_referrals(43), [])
        await self.store.record_referral_network(43, INV_NETWORK)
        self.assertEqual(await self.store.settle_referrals(43), [])
        await self.store.record_referral_network(42, REF_NETWORK)
        results = await asyncio.gather(*(self.store.settle_referrals(uid) for uid in (42, 43) * 12))
        awards = [row for result in results for row in result]
        self.assertEqual(awards, [{"referrer_id": 42, "invited_id": 43, "reward_cents": 2500, "invited_cents": 3}])
        self.assertEqual(await self.store.wallet_balance(42), 7500)
        self.assertEqual(await self.store.wallet_balance(43), 5003)
        self.assertEqual(await self.store.referral_count(42), 1)
        self.assertEqual((await self.store.referral_top())[0]["count"], 1)
        self.assertEqual((await self.store.referral_guard_summary(43))["own_status"], "credited")

    async def test_queue_keeps_first_referrer_reward_and_deadline_even_after_usage(self):
        claims = await asyncio.gather(*(self.store.queue_referral(42, 43, reward_cents=1234, invited_cents=7) for _ in range(20)))
        self.assertEqual(sum(row["created"] for row in claims), 1)
        expiry = self.store._referrals[43]["expires_at"]
        await self.store.try_consume(43)
        self.now.return_value += timedelta(days=2)
        self.assertEqual(await self.store.queue_referral(42, 43, reward_cents=9999), {"status": "pending", "created": False})
        self.assertEqual(await self.store.queue_referral(44, 43), {"status": "used", "created": False})
        self.assertEqual(self.store._referrals[43]["expires_at"], expiry)
        await self.verify_pair()
        self.assertFalse(await self.store.claim_referral(42, 43, reward_cents=5))
        awards = await self.store.settle_referrals(43)
        self.assertEqual(awards[0]["reward_cents"], 1234)
        self.assertEqual(awards[0]["invited_cents"], 7)
        self.assertEqual(await self.store.wallet_balance(42), 6234)
        self.assertEqual(await self.store.wallet_balance(43), 5006)

    async def test_invalid_ids_do_not_alias_boolean_float_or_string_users(self):
        for value in (True, False, 42.0, "42", None, 0, -1, MAX_USER_ID + 1):
            with self.subTest(value=value):
                self.assertEqual((await self.store.queue_referral(value, 43))["status"], "invalid")
                self.assertEqual((await self.store.queue_referral(42, value))["status"], "invalid")
        self.assertEqual((await self.store.queue_referral(42, 42))["status"], "invalid")
        self.assertEqual(self.store._referrals, {})
        await self.store.ensure_user(MAX_USER_ID, None, None)
        self.store._users[MAX_USER_ID]["created_at"] = BASE_TIME
        self.assertTrue((await self.store.queue_referral(42, MAX_USER_ID))["created"])

    async def test_queue_requires_existing_unbanned_accounts(self):
        self.assertEqual((await self.store.queue_referral(999, 43))["status"], "not_found")
        self.assertEqual((await self.store.queue_referral(42, 999))["status"], "not_found")
        for uid in (42, 43):
            await self.store.set_banned(uid, True)
            self.assertEqual((await self.store.queue_referral(42, 43))["status"], "banned")
            await self.store.set_banned(uid, False)
        self.assertEqual(self.store._referrals, {})

    async def test_queue_checks_registration_age_and_all_prior_usage(self):
        for created in (BASE_TIME - timedelta(days=2), BASE_TIME + timedelta(seconds=1), None):
            self.store._users[43]["created_at"] = created
            self.assertEqual((await self.store.queue_referral(42, 43))["status"], "not_new")
        self.store._users[43]["created_at"] = BASE_TIME - timedelta(hours=24)
        self.assertTrue((await self.store.queue_referral(42, 43))["created"])
        await self.store.try_consume(44)
        await self.store.spend_image(45)
        self.assertEqual((await self.store.queue_referral(42, 44))["status"], "used")
        self.assertEqual((await self.store.queue_referral(42, 45))["status"], "used")

    async def test_invalid_amounts_and_windows_cannot_create_queue_rows(self):
        for cents in (True, 1.5, -1, MAX_BALANCE_CENTS + 1, "2500"):
            for key in ("reward_cents", "invited_cents"):
                with self.subTest(cents=cents, key=key), self.assertRaises(ValueError):
                    await self.store.queue_referral(42, 43, **{key: cents})
        for window in (True, 0, -1, 1.5, "86400", 2**31):
            with self.subTest(window=window), self.assertRaises(ValueError):
                await self.store.queue_referral(42, 43, window)
        self.assertEqual(self.store._referrals, {})

    async def test_legacy_paid_rows_stay_paid_and_are_never_refilled(self):
        self.store._users[43]["created_at"] = datetime.now(UTC)
        self.assertTrue(await self.store.claim_referral(42, 43, reward_cents=5, invited_cents=3))
        # Also represent an in-memory row created by the old implementation.
        self.store._referrals[44] = {"referrer_id": 42, "invited_id": 44, "created_at": BASE_TIME}
        self.assertEqual(await self.store.queue_referral(42, 43), {"status": "credited", "created": False})
        self.assertEqual(await self.store.queue_referral(42, 44), {"status": "credited", "created": False})
        self.assertEqual((await self.store.queue_referral(45, 43))["status"], "used")
        await self.verify_pair()
        self.assertEqual(await self.store.settle_referrals(42), [])
        self.assertEqual(await self.store.wallet_balance(42), 5005)
        self.assertEqual(await self.store.wallet_balance(43), 5003)
        self.assertEqual(await self.store.referral_count(42), 2)
        self.assertEqual((await self.store.referral_guard_summary(42))["credited"], 2)

    async def test_pending_expires_after_seven_days_without_rebinding(self):
        await self.store.queue_referral(42, 43)
        self.assertEqual(self.store._referrals[43]["expires_at"], BASE_TIME + REFERRAL_TTL)
        self.now.return_value += REFERRAL_TTL
        self.assertEqual(await self.store.settle_referrals(42), [])
        self.assertEqual((await self.store.referral_guard_summary(43))["own_status"], "expired")
        self.assertEqual(await self.store.queue_referral(42, 43), {"status": "expired", "created": False})
        self.assertEqual(await self.store.review_referral(43, True), {"status": "unchanged"})
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_both_verifications_must_be_recent(self):
        await self.store.queue_referral(42, 43)
        await self.verify_pair()
        self.now.return_value += timedelta(hours=24, microseconds=1)
        self.assertTrue((await self.store.referral_guard_summary(42))["check_required"])
        self.assertEqual(await self.store.settle_referrals(43), [])
        await self.store.record_referral_network(43, INV_NETWORK)
        self.assertEqual(await self.store.settle_referrals(43), [])
        await self.store.record_referral_network(42, REF_NETWORK)
        self.assertEqual(len(await self.store.settle_referrals(43)), 1)

    async def test_verifications_are_valid_at_exact_twenty_four_hour_boundary(self):
        await self.store.queue_referral(42, 43)
        await self.verify_pair()
        self.now.return_value += timedelta(hours=24)
        self.assertFalse((await self.store.referral_guard_summary(42))["check_required"])
        self.assertEqual(len(await self.store.settle_referrals(43)), 1)

    async def test_network_counts_unique_users_and_warns_once_under_concurrency(self):
        first = await self.store.record_referral_network(42, REF_NETWORK.upper())
        self.assertEqual(first, {"network_accounts": 1, "warning": False, "new_warning": False})
        for _ in range(5):
            self.assertEqual((await self.store.record_referral_network(42, REF_NETWORK))["network_accounts"], 1)
        warnings = await asyncio.gather(*(self.store.record_referral_network(43, REF_NETWORK) for _ in range(30)))
        self.assertEqual(sum(row["new_warning"] for row in warnings), 1)
        self.assertTrue(all(row["network_accounts"] == 2 and row["warning"] for row in warnings))
        self.assertTrue((await self.store.record_referral_network(42, REF_NETWORK))["new_warning"])
        self.assertFalse((await self.store.record_referral_network(42, REF_NETWORK))["new_warning"])
        self.assertEqual(len(self.store._referral_networks), 2)
        self.assertFalse(await self.store.is_banned(42))
        self.assertFalse(await self.store.is_banned(43))

    async def test_warning_cooldown_is_durable_across_network_changes(self):
        await self.store.record_referral_network(43, REF_NETWORK)
        self.assertTrue((await self.store.record_referral_network(42, REF_NETWORK))["new_warning"])
        await self.store.record_referral_network(44, OTHER_NETWORK)
        self.assertFalse((await self.store.record_referral_network(42, OTHER_NETWORK))["new_warning"])
        self.now.return_value += timedelta(hours=25)
        await self.store.record_referral_network(44, OTHER_NETWORK)
        self.assertTrue((await self.store.record_referral_network(42, OTHER_NETWORK))["new_warning"])

    async def test_network_requires_fingerprint_and_existing_valid_user(self):
        for value in ("127.0.0.1", "a" * 63, "a" * 65, "g" * 64, "a" * 64 + "\n", None, 3):
            with self.subTest(value=value), self.assertRaises(ValueError):
                await self.store.record_referral_network(42, value)
        for uid in (True, 42.0, 0, -1, MAX_USER_ID + 1, 999):
            with self.subTest(uid=uid), self.assertRaises(ValueError):
                await self.store.record_referral_network(uid, REF_NETWORK)
        self.assertEqual(self.store._referral_networks, {})

    async def test_observations_expire_and_cleanup_is_bounded(self):
        old = BASE_TIME - NETWORK_RETENTION - timedelta(seconds=1)
        for index in range(PURGE_LIMIT + 5):
            self.store._referral_networks[(43, f"{index:064x}")] = {"first_seen": old, "last_seen": old}
        self.store._referral_network_state[43] = {"fingerprint": INV_NETWORK, "verified_at": old, "user_warned_at": old}
        result = await self.store.record_referral_network(42, REF_NETWORK)
        self.assertEqual(result["network_accounts"], 1)
        self.assertEqual(len(self.store._referral_networks), 6)
        self.assertNotIn(43, self.store._referral_network_state)
        self.now.return_value += timedelta(hours=25)
        result = await self.store.record_referral_network(43, REF_NETWORK)
        self.assertEqual(result["network_accounts"], 1)
        self.assertFalse(result["warning"])

    async def test_shared_pair_history_holds_after_both_switch_networks(self):
        await self.store.queue_referral(42, 43)
        await self.store.record_referral_network(42, OTHER_NETWORK)
        await self.store.record_referral_network(43, OTHER_NETWORK)
        self.now.return_value += timedelta(days=2)
        await self.verify_pair()
        self.assertEqual(await self.store.settle_referrals(43), [])
        self.assertEqual(self.store._referrals[43]["reason"], "shared_ip")
        for uid in (42, 43):
            summary = await self.store.referral_guard_summary(uid)
            self.assertTrue(summary["warning"])
            self.assertEqual(summary["network_accounts"], 1)
            self.assertFalse(await self.store.is_banned(uid))
        self.assertEqual(await self.store.referral_count(42), 0)
        self.assertEqual(await self.store.referral_top(), [])
        self.now.return_value += timedelta(days=35)
        await self.verify_pair()
        self.assertEqual(await self.store.settle_referrals(43), [])
        self.assertEqual(self.store._referrals[43]["status"], "review")

    async def test_invited_sharing_recent_network_with_any_account_holds(self):
        await self.store.queue_referral(42, 43)
        await self.store.record_referral_network(44, INV_NETWORK)
        await self.verify_pair()
        self.assertEqual(await self.store.settle_referrals(42), [])
        self.assertEqual(self.store._referrals[43]["reason"], "shared_invited_ip")
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_old_third_party_network_and_referrer_sharing_allow_clean_invite(self):
        self.now.return_value -= timedelta(days=2)
        await self.store.record_referral_network(44, INV_NETWORK)
        self.now.return_value = BASE_TIME
        await self.store.queue_referral(42, 43)
        await self.store.record_referral_network(45, REF_NETWORK)
        await self.verify_pair()
        self.assertEqual(len(await self.store.settle_referrals(43)), 1)
        self.assertTrue((await self.store.referral_guard_summary(42))["warning"])

    async def test_new_bans_hold_pending_and_are_rechecked_before_manual_approval(self):
        for uid in (42, 43):
            with self.subTest(uid=uid):
                store = MemoryStore()
                await store.ensure_user(42, None, None)
                await store.ensure_user(43, None, None)
                store._users[43]["created_at"] = BASE_TIME
                await store.queue_referral(42, 43)
                await store.set_banned(uid, True)
                self.assertEqual(await store.settle_referrals(43), [])
                self.assertEqual(store._referrals[43]["reason"], "banned")
                self.assertEqual(await store.review_referral(43, True, reviewed_by=99), {"status": "banned"})
                self.assertIsNone(store._referrals[43]["reviewed_at"])
                self.assertEqual(await store.wallet_balance(42), 5000)

    async def test_summary_separates_statuses_and_exposes_no_ids_or_fingerprints(self):
        await self.hold_pair()
        await self.store.queue_referral(42, 44)
        self.store._users[45]["created_at"] = datetime.now(UTC)
        await self.store.claim_referral(42, 45, reward_cents=5)
        summary = await self.store.referral_guard_summary(42)
        self.assertEqual(summary, {"pending": 1, "review": 1, "credited": 1, "network_accounts": 2,
                                   "warning": True, "check_required": False, "own_status": "none"})
        self.assertEqual(await self.store.referral_count(42), 1)
        self.assertEqual(set(summary), {"pending", "review", "credited", "network_accounts", "warning", "check_required", "own_status"})
        self.assertNotIn(REF_NETWORK, str(summary))
        self.assertTrue((await self.store.referral_guard_summary(44))["check_required"])

    async def test_settlement_limit_and_atomic_debt_repayment(self):
        await self.store.reverse_balance(42, 5009)
        await self.store.reverse_balance(43, 5002)
        for uid in (43, 44):
            await self.store.queue_referral(42, uid)
            await self.store.record_referral_network(uid, f"{uid:064x}")
        await self.store.record_referral_network(42, REF_NETWORK)
        self.assertEqual(len(await self.store.settle_referrals(42, limit=1)), 1)
        self.assertEqual(await self.store.wallet_balance(42), 2491)
        self.assertEqual(await self.store.wallet_balance(43), 1)
        self.assertEqual((await self.store.referral_guard_summary(42))["pending"], 1)
        self.assertEqual(len(await self.store.settle_referrals(42, limit=1)), 1)
        self.assertEqual(await self.store.wallet_balance(42), 4991)

    async def test_wallet_overflow_rolls_back_both_awards_and_statuses(self):
        await self.store.queue_referral(42, 43)
        await self.verify_pair()
        await self.store.add_balance(43, MAX_BALANCE_CENTS - 5000)
        with self.assertRaises(ValueError):
            await self.store.settle_referrals(43)
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertEqual(await self.store.wallet_balance(43), MAX_BALANCE_CENTS)
        self.assertEqual(self.store._referrals[43]["status"], "pending")
        self.assertIsNone(self.store._referrals[43]["credited_at"])

    async def test_manual_override_returns_award_and_records_original_hold_and_reviewer(self):
        await self.hold_pair()
        items = await self.store.referral_review_items(limit=1)
        self.assertEqual(items, [{"referrer_id": 42, "invited_id": 43, "reward_cents": 2500, "invited_cents": 3,
                                  "status": "review", "reason": "shared_ip", "created_at": BASE_TIME}])
        self.now.return_value += timedelta(days=40)
        # Staff may explicitly override the hold without fresh or unique IPs.
        result = await self.store.review_referral(43, True, reviewed_by=99)
        self.assertEqual(result, {"status": "credited", "referrer_id": 42, "invited_id": 43,
                                  "reward_cents": 2500, "invited_cents": 3})
        row = self.store._referrals[43]
        self.assertEqual(row["reviewed_by"], 99)
        self.assertEqual(row["reviewed_at"], self.now.return_value)
        self.assertEqual(row["reason"], "shared_ip")
        self.assertEqual(await self.store.referral_review_items(), [])
        self.assertEqual(await self.store.wallet_balance(42), 7500)
        self.assertEqual(await self.store.wallet_balance(43), 5003)

    async def test_concurrent_manual_approvals_only_pay_once_and_keep_first_audit(self):
        await self.hold_pair()
        decisions = await asyncio.gather(*(self.store.review_referral(43, True, reviewed_by=uid) for uid in range(100, 125)))
        self.assertEqual(sum(row["status"] == "credited" for row in decisions), 1)
        self.assertEqual(sum(row["status"] == "unchanged" for row in decisions), 24)
        self.assertEqual(await self.store.review_referral(43, False, reviewed_by=500), {"status": "unchanged"})
        self.assertEqual(self.store._referrals[43]["reviewed_by"], 100)
        self.assertEqual(await self.store.wallet_balance(42), 7500)
        self.assertEqual(await self.store.wallet_balance(43), 5003)

    async def test_concurrent_manual_rejections_never_award_or_reopen(self):
        await self.hold_pair()
        decisions = await asyncio.gather(*(self.store.review_referral(43, False, reviewed_by=99) for _ in range(20)))
        self.assertEqual(sum(row["status"] == "rejected" for row in decisions), 1)
        self.assertEqual(await self.store.review_referral(43, True), {"status": "unchanged"})
        self.assertEqual((await self.store.queue_referral(42, 43))["status"], "rejected")
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertEqual(await self.store.wallet_balance(43), 5000)
        self.assertEqual(self.store._referrals[43]["reviewed_by"], 99)

    async def test_manual_approval_failure_leaves_audit_and_both_wallets_untouched(self):
        await self.hold_pair()
        await self.store.add_balance(43, MAX_BALANCE_CENTS - 5000)
        with self.assertRaises(ValueError):
            await self.store.review_referral(43, True, reviewed_by=99)
        self.assertEqual(self.store._referrals[43]["status"], "review")
        self.assertIsNone(self.store._referrals[43]["reviewed_at"])
        self.assertEqual(await self.store.wallet_balance(42), 5000)

    async def test_only_review_rows_accept_decisions_and_decision_types_are_strict(self):
        self.assertEqual(await self.store.review_referral(43, True), {"status": "unchanged"})
        await self.store.queue_referral(42, 43)
        self.assertEqual(await self.store.review_referral(43, True), {"status": "unchanged"})
        self.assertEqual(await self.store.review_referral(43, False), {"status": "unchanged"})
        for approve, reviewer in ((1, 99), ("false", 99), (True, True), (True, -1), (False, MAX_USER_ID + 1)):
            with self.subTest(approve=approve, reviewer=reviewer), self.assertRaises(ValueError):
                await self.store.review_referral(43, approve, reviewed_by=reviewer)


if __name__ == "__main__":
    unittest.main()
