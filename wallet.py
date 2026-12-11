"""Атомарные кошельки и одноразовые квитанции для возврата неудачных операций."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from billing import (
    IMAGE_COST_CENTS,
    IMAGE_CREDIT_CENTS,
    INITIAL_BALANCE_CENTS,
    MAX_BALANCE_CENTS,
    REQUEST_CREDIT_CENTS,
    TEXT_COST_CENTS,
    validate_cents,
    wallet_payload,
)


def _day():
    return datetime.now(UTC).date()


def _price(kind: str) -> int:
    if kind not in {"text", "image"}:
        raise ValueError("Неизвестная операция кошелька")
    return IMAGE_COST_CENTS if kind == "image" else TEXT_COST_CENTS


class MemoryWallet:
    def _ensure_memory_wallet(self, user_id: int) -> dict:
        user = self._users.setdefault(user_id, {})
        wallets = self.__dict__.setdefault("_wallets", {})
        if user_id not in wallets:
            balance = (INITIAL_BALANCE_CENTS
                       + max(0, int(user.get("bonus_requests", 0))) * REQUEST_CREDIT_CENTS
                       + max(0, int(self._image_credits.get(user_id, 0))) * IMAGE_CREDIT_CENTS)
            wallets[user_id] = {"balance": balance, "spent": 0, "debt": 0}
        return wallets[user_id]

    async def wallet_balance(self, user_id: int) -> int:
        wallet = self._ensure_memory_wallet(user_id)
        return int(wallet["balance"] - wallet["debt"])

    async def wallet_snapshot(self, user_id: int) -> dict[str, int]:
        wallet = self._ensure_memory_wallet(user_id)
        today = sum(row["cents"] for row in self.__dict__.get("_wallet_receipts", {}).values()
                    if row["user_id"] == user_id and row["day"] == _day() and not row["refunded"])
        return wallet_payload(wallet["balance"] - wallet["debt"], wallet["spent"], today)

    @staticmethod
    def _credit_memory_wallet(wallet: dict, cents: int) -> int:
        # Если потраченная покупка возвращена, новые начисления сначала
        # погашают её остаток. Возврат незавершённой операции не создаёт денег.
        repay = min(wallet["debt"], max(0, cents))
        wallet["debt"] -= repay
        wallet["balance"] = max(0, wallet["balance"] + cents - repay)
        return wallet["balance"] - wallet["debt"]

    async def add_balance(self, user_id: int, cents: int) -> int:
        validate_cents(cents)
        wallet = self._ensure_memory_wallet(user_id)
        balance = max(0, wallet["balance"] + cents - min(wallet["debt"], max(0, cents)))
        if balance > MAX_BALANCE_CENTS:
            raise ValueError("Слишком большой баланс")
        return self._credit_memory_wallet(wallet, cents)

    async def reverse_balance(self, user_id: int, cents: int) -> int:
        validate_cents(cents)
        if cents < 0:
            raise ValueError("Возврат не может быть отрицательным")
        wallet = self._ensure_memory_wallet(user_id)
        wallet["debt"] += max(0, cents - wallet["balance"])
        wallet["balance"] = max(0, wallet["balance"] - cents)
        return wallet["balance"] - wallet["debt"]

    async def reserve_credits(self, user_id: int, kind: str = "text") -> str | None:
        cents = _price(kind)
        wallet = self._ensure_memory_wallet(user_id)
        if wallet["debt"] or wallet["balance"] < cents:
            return None
        receipt = uuid4().hex
        day = _day()
        # Здесь нет await: проверка, списание и запись квитанции неделимы для loop.
        wallet["balance"] -= cents
        wallet["spent"] += cents
        self.__dict__.setdefault("_wallet_receipts", {})[receipt] = {
            "user_id": user_id, "cents": cents, "kind": kind, "day": day, "refunded": False,
        }
        usage = self._image_usage if kind == "image" else self._usage
        old_day, count = usage.get(user_id, (day, 0))
        usage[user_id] = day, (count if old_day == day else 0) + 1
        if kind == "image":
            self._image_totals[user_id] += 1
        else:
            self._total_requests[user_id] += 1
            self._daily[day] += 1
        return receipt

    async def refund_credits(self, user_id: int, receipt: str) -> None:
        row = self.__dict__.get("_wallet_receipts", {}).get(receipt)
        if not row or row["user_id"] != user_id or row["refunded"]:
            return
        wallet = self._ensure_memory_wallet(user_id)
        row["refunded"] = True
        self._credit_memory_wallet(wallet, row["cents"])
        wallet["spent"] -= row["cents"]
        usage = self._image_usage if row["kind"] == "image" else self._usage
        day, count = usage.get(user_id, (row["day"], 0))
        if day == row["day"]:
            usage[user_id] = day, max(0, count - 1)
        if row["kind"] == "image":
            self._image_totals[user_id] = max(0, self._image_totals[user_id] - 1)
        else:
            self._total_requests[user_id] = max(0, self._total_requests[user_id] - 1)
            self._daily[row["day"]] = max(0, self._daily[row["day"]] - 1)


class PostgresWallet:
    async def _ensure_wallet(self, conn, user_id: int) -> None:
        await conn.execute("INSERT INTO users (user_id) VALUES ($1) ON CONFLICT DO NOTHING", user_id)
        await conn.execute(
            """
            INSERT INTO credit_wallets (user_id, balance_cents)
            SELECT user_id, $2::bigint + GREATEST(0, bonus_requests)::bigint * $3
                   + GREATEST(0, image_credits)::bigint * $4
            FROM users WHERE user_id = $1
            ON CONFLICT (user_id) DO NOTHING
            """, user_id, INITIAL_BALANCE_CENTS, REQUEST_CREDIT_CENTS, IMAGE_CREDIT_CENTS,
        )

    async def wallet_balance(self, user_id: int) -> int:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                await self._ensure_wallet(conn, user_id)
                return int(await conn.fetchval("SELECT balance_cents - debt_cents FROM credit_wallets WHERE user_id = $1", user_id))

    async def wallet_snapshot(self, user_id: int) -> dict[str, int]:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                await self._ensure_wallet(conn, user_id)
                row = await conn.fetchrow(
                    """
                    SELECT w.balance_cents - w.debt_cents AS balance_cents, w.spent_cents,
                           COALESCE((SELECT sum(cents) FROM credit_reservations
                                     WHERE user_id = $1 AND day = (now() AT TIME ZONE 'UTC')::date
                                           AND refunded_at IS NULL), 0) AS spent_today
                    FROM credit_wallets w WHERE w.user_id = $1
                    """, user_id,
                )
                return wallet_payload(int(row["balance_cents"]), int(row["spent_cents"]), int(row["spent_today"]))

    async def _add_balance(self, conn, user_id: int, cents: int) -> int:
        validate_cents(cents)
        await self._ensure_wallet(conn, user_id)
        value = await conn.fetchval(
            """
            UPDATE credit_wallets SET
                balance_cents = GREATEST(0, balance_cents + $2 - LEAST(debt_cents, GREATEST(0, $2))),
                debt_cents = GREATEST(0, debt_cents - GREATEST(0, $2)), updated_at = now()
            WHERE user_id = $1 AND balance_cents + $2 - LEAST(debt_cents, GREATEST(0, $2)) <= $3
            RETURNING balance_cents - debt_cents
            """, user_id, cents, MAX_BALANCE_CENTS,
        )
        if value is None:
            raise ValueError("Слишком большой баланс")
        return int(value)

    async def add_balance(self, user_id: int, cents: int) -> int:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                return await self._add_balance(conn, user_id, cents)

    async def _reverse_balance(self, conn, user_id: int, cents: int) -> int:
        validate_cents(cents)
        if cents < 0:
            raise ValueError("Возврат не может быть отрицательным")
        await self._ensure_wallet(conn, user_id)
        return int(await conn.fetchval(
            """
            UPDATE credit_wallets SET balance_cents = GREATEST(0, balance_cents - $2),
                   debt_cents = debt_cents + GREATEST(0, $2 - balance_cents), updated_at = now()
            WHERE user_id = $1 RETURNING balance_cents - debt_cents
            """, user_id, cents,
        ))

    async def reserve_credits(self, user_id: int, kind: str = "text") -> str | None:
        assert self._pool is not None
        cents, receipt = _price(kind), uuid4().hex
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                await self._ensure_wallet(conn, user_id)
                balance = await conn.fetchval(
                    """
                    UPDATE credit_wallets SET balance_cents = balance_cents - $2,
                           spent_cents = spent_cents + $2, updated_at = now()
                    WHERE user_id = $1 AND debt_cents = 0 AND balance_cents >= $2 RETURNING balance_cents
                    """, user_id, cents,
                )
                if balance is None:
                    return None
                day = _day()
                await conn.execute(
                    "INSERT INTO credit_reservations (id, user_id, cents, kind, day) VALUES ($1, $2, $3, $4, $5)",
                    receipt, user_id, cents, kind, day,
                )
                table = "image_usage" if kind == "image" else "usage"
                await conn.execute(
                    f"INSERT INTO {table} (user_id, day, count) VALUES ($1, $2, 1) "
                    f"ON CONFLICT (user_id, day) DO UPDATE SET count = {table}.count + 1",
                    user_id, day,
                )
                return receipt

    async def refund_credits(self, user_id: int, receipt: str) -> None:
        assert self._pool is not None
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                # Возврат и его маркер — одна транзакция. Чужая/повторная
                # квитанция не меняет баланс, даже при конкурентных вызовах.
                row = await conn.fetchrow(
                    """
                    UPDATE credit_reservations SET refunded_at = now()
                    WHERE id = $1 AND user_id = $2 AND refunded_at IS NULL RETURNING cents, kind, day
                    """, receipt, user_id,
                )
                if row is None:
                    return
                await conn.execute(
                    """
                    UPDATE credit_wallets SET balance_cents = balance_cents + GREATEST(0, $2 - debt_cents),
                           debt_cents = GREATEST(0, debt_cents - $2),
                           spent_cents = GREATEST(0, spent_cents - $2), updated_at = now()
                    WHERE user_id = $1
                    """, user_id, row["cents"],
                )
                table = "image_usage" if row["kind"] == "image" else "usage"
                await conn.execute(f"UPDATE {table} SET count = GREATEST(0, count - 1) WHERE user_id = $1 AND day = $2", user_id, row["day"])


WALLET_SCHEMA = """
CREATE TABLE IF NOT EXISTS credit_wallets (
    user_id BIGINT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    balance_cents BIGINT NOT NULL CHECK (balance_cents >= 0),
    debt_cents BIGINT NOT NULL DEFAULT 0 CHECK (debt_cents >= 0),
    spent_cents BIGINT NOT NULL DEFAULT 0 CHECK (spent_cents >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE credit_wallets ADD COLUMN IF NOT EXISTS debt_cents BIGINT NOT NULL DEFAULT 0 CHECK (debt_cents >= 0);
CREATE TABLE IF NOT EXISTS credit_reservations (
    id TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES credit_wallets(user_id) ON DELETE CASCADE,
    cents BIGINT NOT NULL CHECK (cents > 0),
    kind TEXT NOT NULL CHECK (kind IN ('text', 'image')),
    day DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    refunded_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS credit_reservations_user_day_idx
    ON credit_reservations (user_id, day) WHERE refunded_at IS NULL;
"""


async def migrate_wallets(conn) -> None:
    await conn.execute(WALLET_SCHEMA)
    await backfill_wallets(conn)


async def backfill_wallets(conn) -> None:
    # Отдельный первичный ключ делает грант однократным: ни /start, ни рестарт,
    # ни повторный deploy не начисляют $50 ещё раз. Старые остатки сохраняются.
    await conn.execute(
        """
        INSERT INTO credit_wallets (user_id, balance_cents)
        SELECT user_id, $1::bigint + GREATEST(0, bonus_requests)::bigint * $2
               + GREATEST(0, image_credits)::bigint * $3
        FROM users ON CONFLICT (user_id) DO NOTHING
        """, INITIAL_BALANCE_CENTS, REQUEST_CREDIT_CENTS, IMAGE_CREDIT_CENTS,
    )
