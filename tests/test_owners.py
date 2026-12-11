"""Совладельцы имеют одинаковые права без передачи и потери основного владельца."""

import hashlib
import hmac
import json
import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlencode

import admin
import alerts
import miniapp
from config import Settings, load_settings
from roles import (
    ROLE_ADMIN, ROLE_HEAD_ADMIN, ROLE_OWNER, ROLE_SUPPORT,
    RoleFilter, can_assign, can_manage_roles, has_admin_access,
    rank, resolve_role, staff_ids,
)
from store import MemoryStore
from subscription import SubscriptionMiddleware

PRIMARY = 42
SECOND = 6400683741
TOKEN = "123456:TESTTOKEN"


class OwnerSettingsTests(unittest.TestCase):
    def settings_from(self, **env):
        with patch.dict(os.environ, {"BOT_TOKEN": TOKEN, **env}, clear=True), patch("config._load_dotenv"):
            return load_settings()

    def test_second_owner_is_additive_and_backward_compatible(self):
        before = self.settings_from(OWNER_ID="42")
        self.assertEqual(before.all_owner_ids, frozenset({PRIMARY}))
        after = self.settings_from(OWNER_ID="42", OWNER_IDS=f"{SECOND},43;42 {SECOND}")
        self.assertEqual(after.owner_id, PRIMARY)
        self.assertEqual(after.all_owner_ids, frozenset({PRIMARY, SECOND, 43}))
        self.assertTrue(after.is_owner(SECOND))
        self.assertFalse(after.is_owner(True))
        self.assertFalse(after.is_owner(str(SECOND)))
        self.assertFalse(after.is_owner(0))

    def test_optional_owner_list_can_work_without_primary(self):
        settings = self.settings_from(OWNER_IDS=str(SECOND))
        self.assertEqual(settings.owner_id, 0)
        self.assertEqual(settings.all_owner_ids, frozenset({SECOND}))
        self.assertEqual(alerts.target_id(settings), SECOND)

    def test_owner_list_rejects_invalid_or_partial_ids(self):
        for raw in ("0", "-1", "42,bad", "42.0", "1e4", str(2**63), "４２", "42/43"):
            with self.subTest(raw=raw), self.assertRaises(SystemExit):
                self.settings_from(OWNER_ID="42", OWNER_IDS=raw)

    def test_alerts_keep_one_explicit_recipient(self):
        settings = Settings(bot_token=TOKEN, owner_id=PRIMARY, owner_ids=frozenset({SECOND}))
        self.assertEqual(alerts.target_id(settings), PRIMARY)
        settings.alert_chat_id = 123
        self.assertEqual(alerts.target_id(settings), 123)


class OwnerAccessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.settings = Settings(
            bot_token=TOKEN, owner_id=PRIMARY, owner_ids=frozenset({SECOND}),
            admin_ids=frozenset({44, SECOND}), required_channel="channel",
        )
        self.store = MemoryStore()
        for uid in (PRIMARY, SECOND, 43, 44):
            await self.store.ensure_user(uid, None, "Test")
        await self.store.set_role(43, ROLE_HEAD_ADMIN, PRIMARY)

    async def test_all_owners_have_full_role_before_database_overrides(self):
        await self.store.set_role(SECOND, ROLE_SUPPORT, PRIMARY)
        await self.store.set_banned(SECOND, True)
        for uid in (PRIMARY, SECOND):
            with self.subTest(user_id=uid):
                role = await resolve_role(uid, self.settings, self.store)
                self.assertEqual(role, ROLE_OWNER)
                self.assertTrue(has_admin_access(role))
                self.assertTrue(can_manage_roles(role))
                self.assertEqual(rank(role), 100)
                self.assertTrue(await RoleFilter(ROLE_OWNER)(SimpleNamespace(from_user=SimpleNamespace(id=uid)), self.settings, self.store))

    async def test_unconfigured_database_owner_does_not_gain_owner_access(self):
        await self.store.set_role(44, ROLE_OWNER, PRIMARY)
        self.assertEqual(await resolve_role(44, self.settings, self.store), ROLE_ADMIN)
        await self.store.set_role(45, ROLE_OWNER, PRIMARY)
        self.assertIsNone(await resolve_role(45, self.settings, self.store))
        self.assertEqual(await staff_ids(self.store, self.settings, min_role=ROLE_OWNER), [PRIMARY, SECOND])

    async def test_both_owners_can_manage_head_admins_and_neither_can_demote_an_owner(self):
        for actor in (PRIMARY, SECOND):
            allowed, _ = can_assign(actor_role=ROLE_OWNER, actor_id=actor, target_id=43,
                                     target_role=ROLE_HEAD_ADMIN, new_role=ROLE_HEAD_ADMIN, settings=self.settings)
            self.assertTrue(allowed)
            for target in (PRIMARY, SECOND):
                allowed, _ = can_assign(actor_role=ROLE_OWNER, actor_id=actor, target_id=target,
                                         target_role=ROLE_OWNER, new_role=None, settings=self.settings)
                self.assertFalse(allowed)
        allowed, _ = can_assign(actor_role=ROLE_HEAD_ADMIN, actor_id=43, target_id=SECOND,
                                 target_role=ROLE_OWNER, new_role=ROLE_ADMIN, settings=self.settings)
        self.assertFalse(allowed)

    async def test_staff_recipient_lists_include_both_owners_even_if_stale_ban_exists(self):
        await self.store.set_banned(SECOND, True)
        await self.store.set_banned(44, True)
        self.assertEqual(await staff_ids(self.store, self.settings, min_role=ROLE_OWNER), [PRIMARY, SECOND])
        recipients = await staff_ids(self.store, self.settings)
        self.assertIn(PRIMARY, recipients)
        self.assertIn(SECOND, recipients)
        self.assertNotIn(44, recipients)

    async def test_subscription_gate_exempts_all_owners(self):
        for uid in (PRIMARY, SECOND):
            self.assertTrue(await SubscriptionMiddleware._exempt(uid, self.settings, self.store))
        request = SimpleNamespace(app={"miniapp_settings": self.settings, "miniapp_store": self.store, "miniapp_bot": SimpleNamespace()})
        with patch("miniapp.membership", AsyncMock(side_effect=AssertionError("owner must not need subscription"))):
            self.assertIsNone(await miniapp._gate(request, SECOND))

    async def test_bot_roles_show_every_owner_and_protect_ban_commands(self):
        await self.store.set_role(SECOND, ROLE_ADMIN, PRIMARY)
        text, _ = await admin.render_roles(self.store, self.settings, ROLE_OWNER)
        self.assertIn(str(PRIMARY), text)
        self.assertEqual(text.count(str(SECOND)), 1)
        card, _ = await admin.render_role_card(self.store, self.settings, ROLE_OWNER, PRIMARY, SECOND)
        self.assertIn("👑 Владелец", card)
        self.assertIn("OWNER_IDS", card)
        for actor, target in ((PRIMARY, SECOND), (SECOND, PRIMARY), (43, SECOND)):
            message = SimpleNamespace(text=f"/ban {target}", from_user=SimpleNamespace(id=actor), answer=AsyncMock())
            with patch.object(self.store, "set_banned", AsyncMock()) as ban:
                await admin.cmd_ban(message, self.store, self.settings)
                ban.assert_not_awaited()
            self.assertIn("Владельца", message.answer.await_args.args[0])

    def request(self, uid, **body):
        fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": uid, "first_name": "Test"})}
        secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
        fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        return SimpleNamespace(
            app={"miniapp_settings": self.settings, "miniapp_store": self.store, "miniapp_bot": SimpleNamespace(send_message=AsyncMock())},
            headers={}, json=AsyncMock(return_value={"init_data": urlencode(fields), **body}),
        )

    async def api(self, uid, **body):
        response = await miniapp.api_admin(self.request(uid, **body))
        self.assertEqual(response.status, 200, response.text)
        return json.loads(response.text)

    async def test_second_owner_has_admin_api_and_can_assign_head_admin(self):
        response = await self.api(SECOND, op="dash")
        self.assertEqual(response["role"], ROLE_OWNER)
        self.assertTrue(response["can_manage_roles"])
        response = await self.api(SECOND, op="user.role", id=44, role=ROLE_HEAD_ADMIN)
        self.assertTrue(response["ok"], response)
        self.assertEqual(await self.store.get_role(44), ROLE_HEAD_ADMIN)

    async def test_miniapp_lists_and_protects_both_owners(self):
        response = await self.api(SECOND, op="roles")
        self.assertEqual(response["owner_id"], PRIMARY)
        self.assertEqual(response["owner_ids"], [PRIMARY, SECOND])
        self.assertNotIn(SECOND, response["env_admins"])
        card = await self.api(SECOND, op="role.card", id=SECOND)
        self.assertTrue(card["target"]["owner"])
        self.assertEqual(card["target"]["role"], ROLE_OWNER)
        self.assertFalse(any(option["allowed"] for option in card["assignable"]))
        for actor, target in ((PRIMARY, SECOND), (SECOND, PRIMARY), (43, SECOND)):
            result = await self.api(actor, op="user.ban", id=target, banned=True)
            self.assertFalse(result["ok"])
            self.assertFalse(await self.store.is_banned(target))

    async def test_owner_api_is_not_blocked_by_old_user_ban(self):
        await self.store.set_banned(SECOND, True)
        data, error = await miniapp._auth(self.request(SECOND))
        self.assertIsNone(error)
        self.assertEqual(data["user"]["id"], SECOND)
        self.assertEqual((await self.api(SECOND, op="dash"))["role"], ROLE_OWNER)

    async def test_second_owner_can_change_settings_and_own_balance(self):
        response = await self.api(SECOND, op="settings")
        self.assertTrue(response["ok"])
        response = await self.api(SECOND, op="user.balance", id=SECOND, amount="1.00")
        self.assertTrue(response["ok"], response)
        self.assertEqual(await self.store.wallet_balance(SECOND), 5100)

    async def test_other_staff_cannot_reset_an_owners_context(self):
        for uid in (PRIMARY, SECOND):
            await self.store.add_exchange(uid, "private question", "private answer", keep=2)
            response = await self.api(43, op="user.reset", id=uid)
            self.assertFalse(response["ok"])
            self.assertEqual(len(await self.store.history(uid, 10)), 2)
        response = await self.api(SECOND, op="user.reset", id=SECOND)
        self.assertTrue(response["ok"])
        self.assertEqual(await self.store.history(SECOND, 10), [])


if __name__ == "__main__":
    unittest.main()
