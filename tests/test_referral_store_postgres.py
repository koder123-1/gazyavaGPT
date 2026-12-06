"""Real SQL and concurrent pool calls, confined to a disposable test schema.

Only TEST_DATABASE_URL is used. Each test owns a random schema and drops that
schema on completion; search_path never includes existing application tables.
"""

import asyncio
import os
import ssl
import unittest
from uuid import uuid4

import asyncpg

from billing import MAX_BALANCE_CENTS
from referralstore import migrate_referrals
from store import PostgresStore, SCHEMA
from wallet import migrate_wallets


REF_NETWORK = "a" * 64
INV_NETWORK = "b" * 64
OTHER_NETWORK = "c" * 64
# Двадцать операций намеренно сериализуются guard-lock. Удалённая БД добавляет
# сетевую задержку к каждой; это проверка денег и гонок, не локальный benchmark.
CONCURRENT_TIMEOUT = 60


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "TEST_DATABASE_URL is not configured")
class PostgresReferralStoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = PostgresStore(os.environ["TEST_DATABASE_URL"])
        tls = None
        if self.store._ssl:
            tls = ssl.create_default_context()
            if not self.store._ssl_verify:
                tls.check_hostname = False
                tls.verify_mode = ssl.CERT_NONE
        self.admin = await asyncpg.connect(self.store._dsn, ssl=tls, statement_cache_size=0, timeout=20, command_timeout=30)
        self.addAsyncCleanup(self.admin.close)
        self.schema = "referral_test_" + uuid4().hex
        await self.admin.execute('CREATE SCHEMA "' + self.schema + '"')
        self.addAsyncCleanup(self.drop_schema)
        self.pool = await asyncpg.create_pool(
            self.store._dsn, ssl=tls, statement_cache_size=0, min_size=1, max_size=6,
            timeout=20, command_timeout=15, server_settings={"search_path": self.schema},
        )
        self.addAsyncCleanup(self.pool.close)
        self.store._pool = self.pool
        async with self.pool.acquire() as conn:
            self.assertEqual(await conn.fetchval("SELECT current_schema()"), self.schema)
            await conn.execute(SCHEMA)
            await migrate_wallets(conn)
            await migrate_referrals(conn)
        for uid in (42, 43, 44, 45):
            await self.store.ensure_user(uid, f"user{uid}", f"User {uid}")

    async def drop_schema(self):
        await self.admin.execute('DROP SCHEMA "' + self.schema + '" CASCADE')

    async def verify_pair(self, invited_id=43):
        await self.store.record_referral_network(42, REF_NETWORK)
        await self.store.record_referral_network(invited_id, INV_NETWORK)

    async def hold_pair(self):
        await self.store.queue_referral(42, 43)
        await self.store.record_referral_network(42, REF_NETWORK)
        await self.store.record_referral_network(43, REF_NETWORK)
        self.assertEqual(await self.store.settle_referrals(43), [])
        self.assertEqual((await self.store.referral_guard_summary(43))["own_status"], "review")

    async def test_legacy_migration_and_restarts_preserve_paid_and_pending_rows(self):
        async with self.pool.acquire() as conn:
            # Recreate the pre-guard table to exercise ALTER defaults on old data.
            async with conn.transaction():
                await conn.execute("DROP TABLE referrals")
                await conn.execute("CREATE TABLE referrals (invited_id BIGINT PRIMARY KEY, referrer_id BIGINT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())")
                await conn.execute("INSERT INTO referrals (referrer_id, invited_id) VALUES (42, 43)")
                await migrate_referrals(conn)
                row = await conn.fetchrow("SELECT * FROM referrals WHERE invited_id = 43")
                self.assertEqual(row["status"], "credited")
                self.assertEqual(row["reward_cents"], 0)
        self.assertEqual(await self.store.queue_referral(42, 43), {"status": "credited", "created": False})
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertEqual(await self.store.referral_count(42), 1)
        self.assertEqual((await self.store.referral_top())[0]["count"], 1)
        await self.store.queue_referral(42, 44, reward_cents=1234, invited_cents=7)
        async with self.pool.acquire() as conn:
            await conn.execute(SCHEMA)
            await migrate_wallets(conn)
            await migrate_referrals(conn)
            await migrate_referrals(conn)
        self.assertEqual(await self.store.queue_referral(42, 44), {"status": "pending", "created": False})
        await self.verify_pair(44)
        awards = await self.store.settle_referrals(44)
        self.assertEqual(awards[0]["reward_cents"], 1234)
        self.assertEqual(await self.store.wallet_balance(42), 6234)
        self.assertEqual(await self.store.wallet_balance(44), 5007)
        self.assertEqual(await self.store.settle_referrals(43), [])

    async def test_parallel_first_referrers_and_settlements_credit_once(self):
        results = await asyncio.wait_for(asyncio.gather(*(
            self.store.queue_referral(uid, 43) for uid in (42, 44) * 10
        )), timeout=CONCURRENT_TIMEOUT)
        self.assertEqual(sum(row["created"] for row in results), 1)
        referrer_id = await self.pool.fetchval("SELECT referrer_id FROM referrals WHERE invited_id = 43")
        other_id = 44 if referrer_id == 42 else 42
        self.assertEqual((await self.store.queue_referral(other_id, 43))["status"], "used")
        self.assertEqual(await self.store.settle_referrals(43), [])
        await self.store.record_referral_network(43, INV_NETWORK)
        self.assertEqual(await self.store.settle_referrals(43), [])
        await self.store.record_referral_network(referrer_id, REF_NETWORK)
        results = await asyncio.wait_for(asyncio.gather(*(
            self.store.settle_referrals(uid) for uid in (43, referrer_id) * 10
        )), timeout=CONCURRENT_TIMEOUT)
        self.assertEqual(sum(len(rows) for rows in results), 1)
        self.assertEqual(await self.store.wallet_balance(referrer_id), 7500)
        self.assertEqual(await self.store.wallet_balance(43), 5003)
        self.assertEqual(await self.store.wallet_balance(other_id), 5000)
        self.assertEqual(await self.store.referral_count(referrer_id), 1)

    async def test_parallel_network_events_warn_once_and_both_shared_invites_hold(self):
        await self.store.queue_referral(42, 43)
        await self.store.queue_referral(42, 44)
        await self.store.record_referral_network(42, REF_NETWORK)
        await self.store.record_referral_network(43, INV_NETWORK)
        warnings = await asyncio.wait_for(asyncio.gather(*(
            self.store.record_referral_network(44, INV_NETWORK.upper()) for _ in range(20)
        )), timeout=CONCURRENT_TIMEOUT)
        self.assertEqual(sum(row["new_warning"] for row in warnings), 1)
        self.assertTrue(all(row["network_accounts"] == 2 for row in warnings))
        results = await asyncio.wait_for(asyncio.gather(*(
            self.store.settle_referrals(uid) for uid in (42, 43, 44) * 5
        )), timeout=CONCURRENT_TIMEOUT)
        self.assertEqual(sum(len(rows) for rows in results), 0)
        items = await self.store.referral_review_items()
        self.assertEqual({row["invited_id"] for row in items}, {43, 44})
        self.assertTrue(all(row["reason"] == "shared_invited_ip" for row in items))
        self.assertEqual(await self.store.referral_count(42), 0)
        self.assertEqual(await self.store.referral_top(), [])
        self.assertEqual((await self.store.referral_guard_summary(42))["review"], 2)
        for uid in (42, 43, 44):
            self.assertFalse(await self.store.is_banned(uid))
            self.assertEqual(await self.store.wallet_balance(uid), 5000)

    async def test_pair_history_remains_held_after_rotation_and_manual_approval_is_once(self):
        await self.store.queue_referral(42, 43)
        await self.store.record_referral_network(42, OTHER_NETWORK)
        await self.store.record_referral_network(43, OTHER_NETWORK)
        await self.pool.execute("UPDATE referral_networks SET last_seen = clock_timestamp() - interval '2 days', first_seen = clock_timestamp() - interval '3 days'")
        await self.verify_pair()
        self.assertEqual(await self.store.settle_referrals(43), [])
        self.assertEqual((await self.store.referral_review_items())[0]["reason"], "shared_ip")
        await self.store.set_banned(43, True)
        self.assertEqual(await self.store.review_referral(43, True, 99), {"status": "banned"})
        await self.store.set_banned(43, False)
        # No requirement for recent/unique observations during explicit staff override.
        await self.pool.execute("UPDATE referral_network_state SET verified_at = clock_timestamp() - interval '2 days'")
        decisions = await asyncio.wait_for(asyncio.gather(*(
            self.store.review_referral(43, True, 99) for _ in range(20)
        )), timeout=CONCURRENT_TIMEOUT)
        credited = [row for row in decisions if row["status"] == "credited"]
        self.assertEqual(credited, [{"status": "credited", "referrer_id": 42, "invited_id": 43, "reward_cents": 2500, "invited_cents": 3}])
        self.assertEqual(await self.store.review_referral(43, False, 100), {"status": "unchanged"})
        row = await self.pool.fetchrow("SELECT reviewed_by, reviewed_at, reason FROM referrals WHERE invited_id = 43")
        self.assertEqual(row["reviewed_by"], 99)
        self.assertIsNotNone(row["reviewed_at"])
        self.assertEqual(row["reason"], "shared_ip")
        self.assertEqual(await self.store.wallet_balance(42), 7500)
        self.assertEqual(await self.store.wallet_balance(43), 5003)

    async def test_rejection_is_durable_without_credits(self):
        await self.hold_pair()
        decisions = await asyncio.wait_for(asyncio.gather(*(
            self.store.review_referral(43, False, 99) for _ in range(10)
        )), timeout=CONCURRENT_TIMEOUT)
        self.assertEqual(sum(row["status"] == "rejected" for row in decisions), 1)
        self.assertEqual(await self.store.review_referral(43, True), {"status": "unchanged"})
        self.assertEqual(await self.store.queue_referral(42, 43), {"status": "rejected", "created": False})
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertEqual(await self.store.wallet_balance(43), 5000)
        self.assertEqual(await self.pool.fetchval("SELECT reviewed_by FROM referrals WHERE invited_id = 43"), 99)

    async def test_overflow_rolls_back_both_wallets_and_review_or_pending_marker(self):
        await self.store.queue_referral(42, 43)
        await self.verify_pair()
        await self.store.add_balance(43, MAX_BALANCE_CENTS - 5000)
        with self.assertRaises(ValueError):
            await self.store.settle_referrals(43)
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertEqual((await self.store.referral_guard_summary(43))["own_status"], "pending")
        await self.store.record_referral_network(43, REF_NETWORK)
        self.assertEqual(await self.store.settle_referrals(43), [])
        with self.assertRaises(ValueError):
            await self.store.review_referral(43, True, 99)
        self.assertEqual(await self.store.wallet_balance(42), 5000)
        self.assertEqual((await self.store.referral_guard_summary(43))["own_status"], "review")
        self.assertIsNone(await self.pool.fetchval("SELECT reviewed_at FROM referrals WHERE invited_id = 43"))

    async def test_freshness_expiry_and_observation_retention(self):
        await self.store.queue_referral(42, 43)
        await self.verify_pair()
        await self.pool.execute("UPDATE referral_network_state SET verified_at = clock_timestamp() - interval '25 hours' WHERE user_id = 42")
        self.assertEqual(await self.store.settle_referrals(43), [])
        self.assertTrue((await self.store.referral_guard_summary(42))["check_required"])
        await self.pool.execute("UPDATE referrals SET expires_at = clock_timestamp() - interval '1 second' WHERE invited_id = 43")
        self.assertEqual(await self.store.settle_referrals(43), [])
        self.assertEqual((await self.store.referral_guard_summary(43))["own_status"], "expired")
        await self.pool.execute("UPDATE referral_networks SET first_seen = clock_timestamp() - interval '32 days', last_seen = clock_timestamp() - interval '31 days'")
        await self.pool.execute("UPDATE referral_network_state SET verified_at = clock_timestamp() - interval '31 days'")
        result = await self.store.record_referral_network(44, INV_NETWORK)
        self.assertEqual(result, {"network_accounts": 1, "warning": False, "new_warning": False})
        self.assertEqual(await self.pool.fetchval("SELECT count(*) FROM referral_networks"), 1)
        self.assertEqual(await self.pool.fetchval("SELECT count(*) FROM referral_network_state"), 1)

    async def test_settlement_and_daily_bonus_share_consistent_lock_order(self):
        await self.store.queue_referral(42, 43)
        await self.verify_pair()
        results = await asyncio.wait_for(asyncio.gather(
            self.store.settle_referrals(43), self.store.daily_bonus(42), self.store.daily_bonus(43),
            self.store.settle_referrals(42),
        ), timeout=CONCURRENT_TIMEOUT)
        self.assertEqual(len(results[0]) + len(results[3]), 1)
        self.assertEqual(await self.store.wallet_balance(42), 7503)
        self.assertEqual(await self.store.wallet_balance(43), 5006)


if __name__ == "__main__":
    unittest.main()
