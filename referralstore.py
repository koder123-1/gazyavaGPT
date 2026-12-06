"""Referral holds and network fingerprints; callers supply authenticated, trusted observations.

Only HMAC fingerprints reach this module. A shared network is a review signal,
never a ban. The legacy immediate-credit API lives in store.py.
"""

from __future__ import annotations

import re
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from itertools import islice

from billing import MAX_BALANCE_CENTS, validate_cents


MAX_USER_ID = 2**63 - 1
REFERRAL_GUARD_LOCK = 0x524546455252414C  # Stable across processes: "REFERRAL".
NETWORK_FRESHNESS = timedelta(hours=24)
NETWORK_RETENTION = timedelta(days=30)
REFERRAL_TTL = timedelta(days=7)
PURGE_LIMIT = 1_000
FINGERPRINT_RE = re.compile(r"[0-9a-fA-F]{64}")


def _now() -> datetime:
    return datetime.now(UTC)


def _valid_user_id(user_id: int) -> bool:
    return type(user_id) is int and 0 < user_id <= MAX_USER_ID


def _require_user_id(user_id: int) -> None:
    if not _valid_user_id(user_id):
        raise ValueError("Invalid referral user ID")


def _queue_options(window_seconds: int, reward_cents: int, invited_cents: int) -> None:
    if type(window_seconds) is not int or not 0 < window_seconds <= 2**31 - 1:
        raise ValueError("Invalid referral registration window")
    for cents in (reward_cents, invited_cents):
        validate_cents(cents)
        if cents < 0:
            raise ValueError("Referral rewards cannot be negative")


def _fingerprint(fingerprint: str) -> str:
    if not isinstance(fingerprint, str) or FINGERPRINT_RE.fullmatch(fingerprint) is None:
        raise ValueError("Expected a 64-character hexadecimal network fingerprint")
    return fingerprint.lower()


def _limit(limit: int, maximum: int = 200) -> int:
    return min(maximum, max(1, int(limit)))


def _award(row) -> dict:
    return {key: int(row[key]) for key in (
        "referrer_id", "invited_id", "reward_cents", "invited_cents",
    )}


def _review_item(row) -> dict:
    return dict(_award(row), status=row["status"], reason=row["reason"], created_at=row["created_at"])


def _review_options(invited_id: int, approve: bool, reviewed_by: int) -> None:
    _require_user_id(invited_id)
    if type(approve) is not bool:
        raise ValueError("Review decision must be a boolean")
    if type(reviewed_by) is not int or not 0 <= reviewed_by <= MAX_USER_ID:
        raise ValueError("Invalid referral reviewer ID")


class MemoryReferrals:
    # These operations deliberately contain no await: network changes, decisions,
    # and both wallet credits are indivisible on the MemoryStore event loop.
    async def queue_referral(
        self, referrer_id: int, invited_id: int, window_seconds: int = 86400,
        *, reward_cents: int = 2500, invited_cents: int = 3,
    ) -> dict:
        _queue_options(window_seconds, reward_cents, invited_cents)
        if not _valid_user_id(referrer_id) or not _valid_user_id(invited_id) or referrer_id == invited_id:
            return {"status": "invalid", "created": False}
        row = self._referrals.get(invited_id)
        if row is not None:
            status = row.get("status", "credited") if row["referrer_id"] == referrer_id else "used"
            return {"status": status, "created": False}
        referrer = self._users.get(referrer_id)
        invited = self._users.get(invited_id)
        if referrer is None or invited is None:
            return {"status": "not_found", "created": False}
        if referrer.get("banned") or invited.get("banned"):
            return {"status": "banned", "created": False}
        now = _now()
        created = invited.get("created_at")
        if (not isinstance(created, datetime) or created.tzinfo is None
                or not 0 <= (now - created).total_seconds() <= window_seconds):
            return {"status": "not_new", "created": False}
        if self._total_requests.get(invited_id, 0) > 0 or self._image_totals.get(invited_id, 0) > 0:
            return {"status": "used", "created": False}
        self._referrals[invited_id] = {
            "referrer_id": referrer_id, "invited_id": invited_id,
            "status": "pending", "reward_cents": reward_cents, "invited_cents": invited_cents,
            "created_at": now, "expires_at": now + REFERRAL_TTL,
            "reason": None, "credited_at": None, "reviewed_by": None, "reviewed_at": None,
        }
        return {"status": "pending", "created": True}

    async def record_referral_network(self, user_id: int, fingerprint: str) -> dict:
        _require_user_id(user_id)
        fingerprint = _fingerprint(fingerprint)
        if user_id not in self._users:
            raise ValueError("Referral user does not exist")
        now = _now()
        cutoff = now - NETWORK_RETENTION
        stale = (key for key, row in self._referral_networks.items() if row["last_seen"] < cutoff)
        for key in list(islice(stale, PURGE_LIMIT)):
            del self._referral_networks[key]
        stale_users = (uid for uid, row in self._referral_network_state.items() if row["verified_at"] < cutoff)
        for uid in list(islice(stale_users, PURGE_LIMIT)):
            del self._referral_network_state[uid]
        observation = self._referral_networks.setdefault(
            (user_id, fingerprint), {"first_seen": now, "last_seen": now},
        )
        if observation["last_seen"] < cutoff:
            observation["first_seen"] = now
        observation["last_seen"] = now
        state = self._referral_network_state.setdefault(user_id, {"user_warned_at": None})
        state.update(fingerprint=fingerprint, verified_at=now)
        count = self._memory_network_accounts(fingerprint, now)
        warned = state["user_warned_at"]
        new_warning = count >= 2 and (warned is None or warned <= now - NETWORK_FRESHNESS)
        if new_warning:
            state["user_warned_at"] = now
        return {"network_accounts": count, "warning": count >= 2, "new_warning": new_warning}

    def _memory_network_accounts(self, fingerprint: str, now: datetime) -> int:
        return sum(1 for (_, network), row in self._referral_networks.items()
                   if network == fingerprint and row["last_seen"] >= now - NETWORK_FRESHNESS)

    def _memory_referral_reason(self, row: dict, now: datetime) -> str | None:
        recent = now - NETWORK_FRESHNESS
        retained = now - NETWORK_RETENTION
        referrer_networks = {network for (uid, network), obs in self._referral_networks.items()
                             if uid == row["referrer_id"] and obs["last_seen"] >= retained}
        invited_networks = {network for (uid, network), obs in self._referral_networks.items()
                            if uid == row["invited_id"] and obs["last_seen"] >= retained}
        if referrer_networks & invited_networks:
            return "shared_ip"
        invited_recent = {network for (uid, network), obs in self._referral_networks.items()
                          if uid == row["invited_id"] and obs["last_seen"] >= recent}
        if any(uid != row["invited_id"] and network in invited_recent and obs["last_seen"] >= recent
               for (uid, network), obs in self._referral_networks.items()):
            return "shared_invited_ip"
        return None

    def _prepare_memory_referral_credits(self, awards: list[dict]) -> dict[int, dict]:
        wallets: dict[int, dict] = {}
        for row in awards:
            for uid, cents in sorted(((row["referrer_id"], row["reward_cents"]),
                                      (row["invited_id"], row["invited_cents"]))):
                if uid not in wallets:
                    wallets[uid] = self._ensure_memory_wallet(uid).copy()
                self._credit_memory_wallet(wallets[uid], cents)
                if wallets[uid]["balance"] > MAX_BALANCE_CENTS:
                    raise ValueError("Слишком большой баланс")
        return wallets

    async def settle_referrals(self, user_id: int, limit: int = 50) -> list[dict]:
        _require_user_id(user_id)
        now = _now()
        rows = sorted((row for row in self._referrals.values()
                       if row.get("status", "credited") == "pending"
                       and user_id in (row["referrer_id"], row["invited_id"])),
                      key=lambda row: (row["created_at"], row["invited_id"]))[:_limit(limit)]
        decisions = []
        awards = []
        for row in rows:
            if row["expires_at"] <= now:
                decisions.append((row, "expired", "expired"))
                continue
            users = [self._users.get(uid) for uid in (row["referrer_id"], row["invited_id"])]
            if any(user is None for user in users):
                decisions.append((row, "review", "user_missing"))
                continue
            if any(user.get("banned") for user in users):
                decisions.append((row, "review", "banned"))
                continue
            states = [self._referral_network_state.get(uid) for uid in (row["referrer_id"], row["invited_id"])]
            if any(state is None or state["verified_at"] < now - NETWORK_FRESHNESS for state in states):
                continue
            reason = self._memory_referral_reason(row, now)
            if reason:
                decisions.append((row, "review", reason))
            else:
                decisions.append((row, "credited", None))
                awards.append(_award(row))
        # Preflight the whole batch, including both balances, before mutating it.
        wallets = self._prepare_memory_referral_credits(awards)
        for uid, wallet in wallets.items():
            self._ensure_memory_wallet(uid).update(wallet)
        for row, status, reason in decisions:
            row.update(status=status, reason=reason)
            if status == "credited":
                row["credited_at"] = now
        return awards

    async def referral_guard_summary(self, user_id: int) -> dict:
        _require_user_id(user_id)
        now = _now()
        counts = {"pending": 0, "review": 0, "credited": 0}
        for row in self._referrals.values():
            status = row.get("status", "credited")
            if row["referrer_id"] == user_id and status in counts:
                counts[status] += 1
        own_status = self._referrals.get(user_id, {}).get("status", "credited" if user_id in self._referrals else "none")
        state = self._referral_network_state.get(user_id)
        fresh = state is not None and state["verified_at"] >= now - NETWORK_FRESHNESS
        count = self._memory_network_accounts(state["fingerprint"], now) if fresh else 0
        return dict(counts, network_accounts=count,
                    warning=count >= 2 or own_status == "review" or counts["review"] > 0,
                    check_required=not fresh, own_status=own_status)

    async def referral_review_items(self, limit: int = 10) -> list[dict]:
        rows = sorted((row for row in self._referrals.values() if row.get("status") == "review"),
                      key=lambda row: (row["created_at"], row["invited_id"]))
        return [_review_item(row) for row in rows[:_limit(limit, maximum=1000)]]

    async def review_referral(self, invited_id: int, approve: bool, reviewed_by: int = 0) -> dict:
        _review_options(invited_id, approve, reviewed_by)
        row = self._referrals.get(invited_id)
        if row is None or row.get("status") != "review":
            return {"status": "unchanged"}
        now = _now()
        if approve:
            users = [self._users.get(uid) for uid in (row["referrer_id"], row["invited_id"])]
            if any(user is None for user in users):
                return {"status": "not_found"}
            if any(user.get("banned") for user in users):
                return {"status": "banned"}
            award = _award(row)
            wallets = self._prepare_memory_referral_credits([award])
            for uid, wallet in wallets.items():
                self._ensure_memory_wallet(uid).update(wallet)
            row["credited_at"] = now
        row.update(status="credited" if approve else "rejected", reviewed_by=reviewed_by, reviewed_at=now)
        return dict(_award(row), status="credited") if approve else {"status": "rejected"}


class PostgresReferrals:
    @asynccontextmanager
    async def _referral_transaction(self):
        assert self._pool is not None
        async with self._pool.acquire() as conn, conn.transaction():
            # All network events, queue claims, and automatic/manual settlements
            # share this transaction lock. No hash/Python-process-specific keys.
            await conn.execute("SELECT pg_advisory_xact_lock($1::bigint)", REFERRAL_GUARD_LOCK)
            yield conn

    async def _lock_referral_users(self, conn, user_ids: list[int]) -> dict[int, dict]:
        rows = await conn.fetch(
            "SELECT user_id, banned, created_at FROM users WHERE user_id = ANY($1::bigint[]) "
            "ORDER BY user_id FOR NO KEY UPDATE", sorted(set(user_ids)),
        )
        # NO KEY UPDATE is compatible with wallet FK checks. Lock users before
        # wallets, as daily_bonus does, to avoid an inverted user/wallet lock.
        return {row["user_id"]: row for row in rows}

    async def _credit_referral_awards(self, conn, awards: list[dict]) -> None:
        credits = sorted(pair for row in awards for pair in (
            (row["referrer_id"], row["reward_cents"]), (row["invited_id"], row["invited_cents"]),
        ))
        user_ids = sorted({uid for uid, _ in credits})
        for uid in user_ids:
            await self._ensure_wallet(conn, uid)
        if user_ids:
            await conn.fetch(
                "SELECT user_id FROM credit_wallets WHERE user_id = ANY($1::bigint[]) "
                "ORDER BY user_id FOR UPDATE", user_ids,
            )
        for uid, cents in credits:
            await self._add_balance(conn, uid, cents)

    async def queue_referral(
        self, referrer_id: int, invited_id: int, window_seconds: int = 86400,
        *, reward_cents: int = 2500, invited_cents: int = 3,
    ) -> dict:
        _queue_options(window_seconds, reward_cents, invited_cents)
        if not _valid_user_id(referrer_id) or not _valid_user_id(invited_id) or referrer_id == invited_id:
            return {"status": "invalid", "created": False}
        async with self._referral_transaction() as conn:
            row = await conn.fetchrow("SELECT referrer_id, status FROM referrals WHERE invited_id = $1", invited_id)
            if row is not None:
                return {"status": row["status"] if row["referrer_id"] == referrer_id else "used", "created": False}
            users = await self._lock_referral_users(conn, [referrer_id, invited_id])
            if len(users) != 2:
                return {"status": "not_found", "created": False}
            if any(row["banned"] for row in users.values()):
                return {"status": "banned", "created": False}
            now = await conn.fetchval("SELECT clock_timestamp()")
            if not 0 <= (now - users[invited_id]["created_at"]).total_seconds() <= window_seconds:
                return {"status": "not_new", "created": False}
            used = await conn.fetchval(
                "SELECT EXISTS (SELECT 1 FROM usage WHERE user_id = $1 AND count > 0) "
                "OR EXISTS (SELECT 1 FROM image_usage WHERE user_id = $1 AND count > 0)", invited_id,
            )
            if used:
                return {"status": "used", "created": False}
            value = await conn.fetchval(
                """
                INSERT INTO referrals (referrer_id, invited_id, status, reward_cents, invited_cents, created_at, expires_at)
                VALUES ($1, $2, 'pending', $3, $4, $5, $6)
                ON CONFLICT (invited_id) DO NOTHING RETURNING invited_id
                """, referrer_id, invited_id, reward_cents, invited_cents, now, now + REFERRAL_TTL,
            )
            if value is not None:
                return {"status": "pending", "created": True}
            # An old immediate claim can still race outside the new guard.
            row = await conn.fetchrow("SELECT referrer_id, status FROM referrals WHERE invited_id = $1", invited_id)
            return {"status": row["status"] if row["referrer_id"] == referrer_id else "used", "created": False}

    async def record_referral_network(self, user_id: int, fingerprint: str) -> dict:
        _require_user_id(user_id)
        fingerprint = _fingerprint(fingerprint)
        async with self._referral_transaction() as conn:
            if not await conn.fetchval("SELECT EXISTS (SELECT 1 FROM users WHERE user_id = $1)", user_id):
                raise ValueError("Referral user does not exist")
            now = await conn.fetchval("SELECT clock_timestamp()")
            cutoff = now - NETWORK_RETENTION
            await conn.execute(
                "DELETE FROM referral_networks WHERE ctid IN (SELECT ctid FROM referral_networks "
                "WHERE last_seen < $1 ORDER BY last_seen LIMIT $2)", cutoff, PURGE_LIMIT,
            )
            await conn.execute(
                "DELETE FROM referral_network_state WHERE user_id IN (SELECT user_id FROM referral_network_state "
                "WHERE verified_at < $1 ORDER BY verified_at LIMIT $2)", cutoff, PURGE_LIMIT,
            )
            await conn.execute(
                """
                INSERT INTO referral_networks (user_id, fingerprint, first_seen, last_seen)
                VALUES ($1, $2, $3, $3)
                ON CONFLICT (user_id, fingerprint) DO UPDATE SET last_seen = EXCLUDED.last_seen,
                    first_seen = CASE WHEN referral_networks.last_seen < $4 THEN EXCLUDED.first_seen
                                      ELSE referral_networks.first_seen END
                """, user_id, fingerprint, now, cutoff,
            )
            await conn.execute(
                """
                INSERT INTO referral_network_state (user_id, fingerprint, verified_at) VALUES ($1, $2, $3)
                ON CONFLICT (user_id) DO UPDATE SET fingerprint = EXCLUDED.fingerprint, verified_at = EXCLUDED.verified_at
                """, user_id, fingerprint, now,
            )
            count = int(await conn.fetchval(
                "SELECT count(*) FROM referral_networks WHERE fingerprint = $1 AND last_seen >= $2",
                fingerprint, now - NETWORK_FRESHNESS,
            ))
            new_warning = False
            if count >= 2:
                new_warning = await conn.fetchval(
                    "UPDATE referral_network_state SET user_warned_at = $2 WHERE user_id = $1 "
                    "AND (user_warned_at IS NULL OR user_warned_at <= $3) RETURNING user_id",
                    user_id, now, now - NETWORK_FRESHNESS,
                ) is not None
            return {"network_accounts": count, "warning": count >= 2, "new_warning": new_warning}

    async def _referral_network_reason(self, conn, row, now: datetime) -> str | None:
        flags = await conn.fetchrow(
            """
            SELECT EXISTS (
                SELECT 1 FROM referral_networks a JOIN referral_networks b ON b.fingerprint = a.fingerprint
                WHERE a.user_id = $1 AND b.user_id = $2 AND a.last_seen >= $3 AND b.last_seen >= $3
            ) AS shared_pair,
            EXISTS (
                SELECT 1 FROM referral_networks a JOIN referral_networks b ON b.fingerprint = a.fingerprint
                WHERE a.user_id = $2 AND b.user_id <> a.user_id AND a.last_seen >= $4 AND b.last_seen >= $4
            ) AS shared_invited
            """, row["referrer_id"], row["invited_id"], now - NETWORK_RETENTION, now - NETWORK_FRESHNESS,
        )
        if flags["shared_pair"]:
            return "shared_ip"
        return "shared_invited_ip" if flags["shared_invited"] else None

    async def settle_referrals(self, user_id: int, limit: int = 50) -> list[dict]:
        _require_user_id(user_id)
        async with self._referral_transaction() as conn:
            rows = await conn.fetch(
                "SELECT * FROM referrals WHERE status = 'pending' AND (referrer_id = $1 OR invited_id = $1) "
                "ORDER BY created_at, invited_id LIMIT $2 FOR UPDATE", user_id, _limit(limit),
            )
            if not rows:
                return []
            user_ids = sorted({uid for row in rows for uid in (row["referrer_id"], row["invited_id"])})
            users = await self._lock_referral_users(conn, user_ids)
            now = await conn.fetchval("SELECT clock_timestamp()")
            states = {row["user_id"]: row["verified_at"] for row in await conn.fetch(
                "SELECT user_id, verified_at FROM referral_network_state WHERE user_id = ANY($1::bigint[])", user_ids,
            )}
            awards = []
            for row in rows:
                pair = (row["referrer_id"], row["invited_id"])
                if row["expires_at"] is None or row["expires_at"] <= now:
                    status, reason = "expired", "expired"
                elif any(uid not in users for uid in pair):
                    status, reason = "review", "user_missing"
                elif any(users[uid]["banned"] for uid in pair):
                    status, reason = "review", "banned"
                elif any(uid not in states or states[uid] < now - NETWORK_FRESHNESS for uid in pair):
                    continue
                else:
                    reason = await self._referral_network_reason(conn, row, now)
                    status = "review" if reason else "credited"
                await conn.execute(
                    "UPDATE referrals SET status = $2, reason = $3, credited_at = $4 WHERE invited_id = $1",
                    row["invited_id"], status, reason, now if status == "credited" else None,
                )
                if status == "credited":
                    awards.append(_award(row))
            await self._credit_referral_awards(conn, awards)
            return awards

    async def referral_guard_summary(self, user_id: int) -> dict:
        _require_user_id(user_id)
        async with self._referral_transaction() as conn:
            now = await conn.fetchval("SELECT clock_timestamp()")
            counts = await conn.fetchrow(
                "SELECT count(*) FILTER (WHERE status = 'pending') AS pending, "
                "count(*) FILTER (WHERE status = 'review') AS review, "
                "count(*) FILTER (WHERE status = 'credited') AS credited FROM referrals WHERE referrer_id = $1", user_id,
            )
            own_status = await conn.fetchval("SELECT status FROM referrals WHERE invited_id = $1", user_id) or "none"
            state = await conn.fetchrow("SELECT fingerprint, verified_at FROM referral_network_state WHERE user_id = $1", user_id)
            fresh = state is not None and state["verified_at"] >= now - NETWORK_FRESHNESS
            count = int(await conn.fetchval(
                "SELECT count(*) FROM referral_networks WHERE fingerprint = $1 AND last_seen >= $2",
                state["fingerprint"], now - NETWORK_FRESHNESS,
            )) if fresh else 0
            return dict((key, int(counts[key])) for key in ("pending", "review", "credited")) | {
                "network_accounts": count, "warning": count >= 2 or own_status == "review" or counts["review"] > 0,
                "check_required": not fresh, "own_status": own_status,
            }

    async def referral_review_items(self, limit: int = 10) -> list[dict]:
        async with self._referral_transaction() as conn:
            rows = await conn.fetch(
                "SELECT * FROM referrals WHERE status = 'review' ORDER BY created_at, invited_id LIMIT $1",
                _limit(limit, maximum=1000),
            )
            return [_review_item(row) for row in rows]

    async def review_referral(self, invited_id: int, approve: bool, reviewed_by: int = 0) -> dict:
        _review_options(invited_id, approve, reviewed_by)
        async with self._referral_transaction() as conn:
            row = await conn.fetchrow("SELECT * FROM referrals WHERE invited_id = $1 FOR UPDATE", invited_id)
            if row is None or row["status"] != "review":
                return {"status": "unchanged"}
            if approve:
                users = await self._lock_referral_users(conn, [row["referrer_id"], row["invited_id"]])
                if len(users) != 2:
                    return {"status": "not_found"}
                if any(user["banned"] for user in users.values()):
                    return {"status": "banned"}
                await self._credit_referral_awards(conn, [_award(row)])
            now = await conn.fetchval("SELECT clock_timestamp()")
            await conn.execute(
                "UPDATE referrals SET status = $2, reviewed_by = $3, reviewed_at = $4, credited_at = $5 "
                "WHERE invited_id = $1", invited_id, "credited" if approve else "rejected", reviewed_by, now,
                now if approve else None,
            )
            return dict(_award(row), status="credited") if approve else {"status": "rejected"}


REFERRAL_SCHEMA = """
-- Existing referrals were already paid: defaults preserve them without issuing credits.
ALTER TABLE referrals ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'credited'
    CHECK (status IN ('pending', 'review', 'credited', 'expired', 'rejected'));
ALTER TABLE referrals ADD COLUMN IF NOT EXISTS reward_cents BIGINT NOT NULL DEFAULT 0 CHECK (reward_cents >= 0);
ALTER TABLE referrals ADD COLUMN IF NOT EXISTS invited_cents BIGINT NOT NULL DEFAULT 0 CHECK (invited_cents >= 0);
ALTER TABLE referrals ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ;
ALTER TABLE referrals ADD COLUMN IF NOT EXISTS reason TEXT;
ALTER TABLE referrals ADD COLUMN IF NOT EXISTS credited_at TIMESTAMPTZ;
ALTER TABLE referrals ADD COLUMN IF NOT EXISTS reviewed_by BIGINT;
ALTER TABLE referrals ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS referrals_pending_referrer_idx
    ON referrals (referrer_id, created_at, invited_id) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS referrals_review_idx
    ON referrals (created_at, invited_id) WHERE status = 'review';

CREATE TABLE IF NOT EXISTS referral_networks (
    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    fingerprint TEXT NOT NULL CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
    first_seen TIMESTAMPTZ NOT NULL,
    last_seen TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (user_id, fingerprint)
);
CREATE INDEX IF NOT EXISTS referral_networks_fingerprint_seen_idx ON referral_networks (fingerprint, last_seen, user_id);
CREATE INDEX IF NOT EXISTS referral_networks_seen_idx ON referral_networks (last_seen);
CREATE TABLE IF NOT EXISTS referral_network_state (
    user_id BIGINT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    fingerprint TEXT NOT NULL CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
    verified_at TIMESTAMPTZ NOT NULL,
    user_warned_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS referral_network_state_verified_idx ON referral_network_state (verified_at);
"""


async def migrate_referrals(conn) -> None:
    await conn.execute(REFERRAL_SCHEMA)
