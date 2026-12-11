"""Повторный запуск не берёт DDL-блокировки уже готовой рабочей базы."""

import asyncio
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from dbschema import expected_objects, schema_ready
from store import PostgresStore, SCHEMA
from wallet import WALLET_SCHEMA


class FakePool:
    def __init__(self, conn):
        self.conn = conn
        self.close = AsyncMock()

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


def full_manifest():
    tables, indexes = expected_objects(SCHEMA + WALLET_SCHEMA)
    columns = [{"table_name": table, "column_name": col} for table, fields in tables.items() for col in fields]
    return columns, [{"index_name": name} for name in indexes]


class SchemaTests(unittest.IsolatedAsyncioTestCase):
    async def test_manifest_includes_legacy_extensions_wallets_and_network_tables(self):
        tables, indexes = expected_objects(SCHEMA + WALLET_SCHEMA)
        self.assertIn("bonus_requests", tables["users"])
        self.assertIn("credit_cents", tables["payments"])
        self.assertIn("status", tables["referrals"])
        self.assertIn("debt_cents", tables["credit_wallets"])
        self.assertIn("user_warned_at", tables["referral_network_state"])
        self.assertIn("credit_reservations_user_day_idx", indexes)

    async def test_ready_schema_only_reads_catalogs(self):
        columns, indexes = full_manifest()
        conn = SimpleNamespace(fetch=AsyncMock(side_effect=[columns, indexes]), execute=AsyncMock())
        self.assertTrue(await schema_ready(conn, SCHEMA + WALLET_SCHEMA))
        self.assertEqual(conn.fetch.await_count, 2)
        conn.execute.assert_not_awaited()

    async def test_missing_table_column_or_index_requires_migration(self):
        columns, indexes = full_manifest()
        for absent in ("debt_cents", "credit_cents", "fingerprint"):
            with self.subTest(absent=absent):
                partial = [row for row in columns if row["column_name"] != absent]
                conn = SimpleNamespace(fetch=AsyncMock(return_value=partial))
                self.assertFalse(await schema_ready(conn, SCHEMA + WALLET_SCHEMA))
        conn = SimpleNamespace(fetch=AsyncMock(side_effect=[columns, indexes[:-1]]))
        self.assertFalse(await schema_ready(conn, SCHEMA + WALLET_SCHEMA))
        conn = SimpleNamespace(fetch=AsyncMock(return_value=[]))
        self.assertFalse(await schema_ready(conn, SCHEMA + WALLET_SCHEMA))


class StartupTests(unittest.IsolatedAsyncioTestCase):
    async def test_restart_runs_backfill_without_alter_or_create(self):
        columns, indexes = full_manifest()
        conn = SimpleNamespace(fetch=AsyncMock(side_effect=[columns, indexes]), execute=AsyncMock())
        pool = FakePool(conn)
        store = PostgresStore("postgresql://test.invalid/example")
        with patch("asyncpg.create_pool", AsyncMock(return_value=pool)):
            await store.start()
        statements = [call.args[0] for call in conn.execute.await_args_list]
        self.assertEqual(len(statements), 2)
        self.assertIn("INSERT INTO credit_wallets", statements[0])
        self.assertIn("ON CONFLICT (user_id) DO NOTHING", statements[0])
        self.assertIn("WHERE credit_cents IS NULL", statements[1])
        self.assertFalse(any("ALTER TABLE" in sql or "CREATE TABLE" in sql for sql in statements))
        pool.close.assert_not_awaited()

    async def test_fresh_database_keeps_schema_and_wallet_migration(self):
        conn = SimpleNamespace(fetch=AsyncMock(return_value=[]), execute=AsyncMock())
        pool = FakePool(conn)
        store = PostgresStore("postgresql://test.invalid/example")
        with patch("asyncpg.create_pool", AsyncMock(return_value=pool)):
            await store.start()
        statements = [call.args[0] for call in conn.execute.await_args_list]
        self.assertEqual(statements[:2], [SCHEMA, WALLET_SCHEMA])
        self.assertIn("INSERT INTO credit_wallets", statements[2])

    async def test_failed_or_cancelled_start_closes_pool_and_preserves_error(self):
        for error in (TimeoutError(), asyncio.CancelledError()):
            with self.subTest(error=type(error).__name__):
                conn = SimpleNamespace(fetch=AsyncMock(side_effect=error), execute=AsyncMock())
                pool = FakePool(conn)
                store = PostgresStore("postgresql://test.invalid/example")
                with patch("asyncpg.create_pool", AsyncMock(return_value=pool)):
                    with self.assertRaises(type(error)):
                        await store.start()
                pool.close.assert_awaited_once()
                self.assertIsNone(store._pool)


if __name__ == "__main__":
    unittest.main()
