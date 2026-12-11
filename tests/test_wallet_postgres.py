"""Проверка SQL в отдельной схеме; корневая транзакция всегда откатывается.

TEST_DATABASE_URL должен разрешать создание схем. Данные существующих таблиц
не читаются и не меняются: search_path содержит только новую тестовую схему.
"""

import os
import ssl
import unittest
from contextlib import asynccontextmanager
from uuid import uuid4
from unittest.mock import AsyncMock, patch

import asyncpg

from store import PostgresStore, SCHEMA
from dbschema import schema_ready
from wallet import WALLET_SCHEMA, migrate_wallets


class TransactionPool:
    def __init__(self, connection):
        self.connection = connection

    @asynccontextmanager
    async def acquire(self):
        yield self.connection

    def __getattr__(self, name):
        return getattr(self.connection, name)


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "TEST_DATABASE_URL is not configured")
class PostgresWalletTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = PostgresStore(os.environ["TEST_DATABASE_URL"])
        tls = None
        if self.store._ssl:
            tls = ssl.create_default_context()
            if not self.store._ssl_verify:
                tls.check_hostname = False
                tls.verify_mode = ssl.CERT_NONE
        self.conn = await asyncpg.connect(self.store._dsn, ssl=tls, statement_cache_size=0, timeout=20, command_timeout=30)
        self.root = self.conn.transaction()
        await self.root.start()
        self.addAsyncCleanup(self.cleanup_database)
        schema = "wallet_test_" + uuid4().hex
        await self.conn.execute('CREATE SCHEMA "' + schema + '"')
        await self.conn.execute('SET LOCAL search_path TO "' + schema + '"')
        self.assertEqual(await self.conn.fetchval("SELECT current_schema()"), schema)
        await self.conn.execute(SCHEMA)
        await migrate_wallets(self.conn)
        self.store._pool = TransactionPool(self.conn)

    async def cleanup_database(self):
        try:
            await self.root.rollback()
        finally:
            await self.conn.close()

    async def test_migration_new_users_debits_and_idempotent_refunds(self):
        # Старый пользователь появляется до миграции кошелька.
        await self.conn.execute("INSERT INTO users (user_id, bonus_requests, image_credits) VALUES (42, 123, 4)")
        await migrate_wallets(self.conn)
        self.assertEqual(await self.store.wallet_balance(42), 5163)
        await self.store.ensure_user(43, "test", "Test")
        self.assertEqual(await self.store.wallet_balance(43), 5000)
        receipt = await self.store.try_consume(42, daily_limit=0)
        image = await self.store.spend_image(42)
        self.assertEqual((await self.store.wallet_snapshot(42))["balance_cents"], 5152)
        self.assertEqual((await self.store.wallet_snapshot(42))["spent_today_cents"], 11)
        await migrate_wallets(self.conn)
        self.assertEqual(await self.store.wallet_balance(42), 5152)
        await self.store.refund_consume(43, receipt)
        await self.store.refund_consume(42, receipt)
        await self.store.refund_consume(42, receipt)
        await self.store.refund_image(42, image)
        self.assertEqual(await self.store.wallet_balance(42), 5163)
        self.assertEqual((await self.store.wallet_snapshot(42))["spent_cents"], 0)
        await self.store.add_balance(42, -5162)
        self.assertIsNone(await self.store.spend_image(42))
        self.assertIsNotNone(await self.store.try_consume(42))
        self.assertIsNone(await self.store.try_consume(42))
        self.assertEqual(await self.store.wallet_balance(42), 0)

    async def test_bonus_promo_purchase_refund_and_bulk_grants(self):
        await self.store.ensure_user(42, "test", "Test")
        first = await self.store.daily_bonus(42)
        second = await self.store.daily_bonus(42)
        self.assertTrue(first["claimed"])
        self.assertFalse(second["claimed"])
        self.assertEqual(first["total"], 5003)
        await self.store.create_promo("TEST", 100, 2, 10, None)
        self.assertEqual((await self.store.redeem_promo("TEST", 42))["status"], "ok")
        self.assertEqual((await self.store.redeem_promo("TEST", 42))["status"], "used")
        self.assertEqual(await self.store.wallet_balance(42), 5123)
        self.assertTrue(await self.store.record_payment(42, 300, 50, "test-charge"))
        self.assertFalse(await self.store.record_payment(42, 300, 50, "test-charge"))
        self.assertEqual(await self.store.wallet_balance(42), 5423)
        payment = await self.store.mark_payment_refunded(1)
        self.assertEqual(payment["balance_cents"], 5123)
        self.assertIsNone(await self.store.mark_payment_refunded(1))
        self.assertEqual(await self.store.wallet_balance(42), 5123)
        self.assertEqual(await self.store.add_bonus_all(25), 1)
        self.assertEqual(await self.store.wallet_balance(42), 5148)
        self.assertEqual((await self.store.user_card(42))["balance_cents"], 5148)
        await self.store.ensure_user(43, "friend", "Friend")
        self.assertTrue(await self.store.claim_referral(42, 43, reward_cents=5, invited_cents=3))
        self.assertFalse(await self.store.claim_referral(42, 43, reward_cents=5, invited_cents=3))
        self.assertEqual(await self.store.wallet_balance(42), 5153)
        self.assertEqual(await self.store.wallet_balance(43), 5003)

    async def test_refunded_purchase_cannot_be_recreated_by_operation_refund(self):
        await self.store.ensure_user(42, "test", "Test")
        await self.store.add_balance(42, -5000)
        await self.store.record_payment(42, 10, 1, "image-purchase")
        image = await self.store.spend_image(42)
        payment = await self.store.mark_payment_refunded(1)
        self.assertEqual(payment["balance_cents"], -10)
        self.assertIsNone(await self.store.try_consume(42))
        await self.store.refund_image(42, image)
        self.assertEqual(await self.store.wallet_balance(42), 0)
        self.assertEqual((await self.store.wallet_snapshot(42))["spent_cents"], 0)
        await self.store.refund_image(42, image)
        self.assertEqual(await self.store.wallet_balance(42), 0)

    async def test_restart_uses_existing_schema_and_keeps_the_spent_balance(self):
        self.assertTrue(await schema_ready(self.conn, SCHEMA + WALLET_SCHEMA))
        await self.store.ensure_user(42, "test", "Test")
        await self.store.try_consume(42)
        await self.store.spend_image(42)
        with patch("asyncpg.create_pool", AsyncMock(return_value=self.store._pool)):
            await self.store.start()
        self.assertEqual(await self.store.wallet_balance(42), 4989)
        await self.conn.execute("ALTER TABLE credit_wallets RENAME COLUMN debt_cents TO missing_debt")
        self.assertFalse(await schema_ready(self.conn, SCHEMA + WALLET_SCHEMA))


if __name__ == "__main__":
    unittest.main()
