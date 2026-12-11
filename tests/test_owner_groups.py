"""Configured owners retain group controls and bypass automatic restrictions."""

import asyncio
import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.types import (
    Chat,
    ChatMemberAdministrator,
    ChatMemberLeft,
    ChatMemberMember,
    ChatMemberUpdated,
    Message,
    User,
)

import antiraid
import captcha
import groupadmin
from config import Settings
from store import MemoryStore

PRIMARY = 42
SECOND = 6400683741
CHAT_ADMIN = 43
MEMBER = 44
BOT_ID = 999
CHAT_ID = -1001
OWNERS = (PRIMARY, SECOND)


def make_user(user_id):
    return User(id=user_id, is_bot=user_id == BOT_ID, first_name=f"User {user_id}")


def make_message(user_id, text="hello", target_id=None):
    fields = {
        "message_id": 10,
        "date": datetime.now(timezone.utc),
        "chat": Chat(id=CHAT_ID, type="supergroup"),
        "from_user": make_user(user_id),
        "text": text,
    }
    if target_id is not None:
        fields["reply_to_message"] = make_message(target_id)
    message = Message(**fields)
    for method in ("reply", "answer", "delete"):
        object.__setattr__(message, method, AsyncMock())
    return message


def make_join(user_id):
    return ChatMemberUpdated(
        chat=Chat(id=CHAT_ID, type="supergroup"),
        from_user=make_user(CHAT_ADMIN),
        date=datetime.now(timezone.utc),
        old_chat_member=ChatMemberLeft(user=make_user(user_id)),
        new_chat_member=ChatMemberMember(user=make_user(user_id)),
    )


def make_bot(*, can_restrict=True):
    async def get_member(chat_id, user_id):
        if user_id not in {BOT_ID, CHAT_ADMIN}:
            return ChatMemberMember(user=make_user(user_id))
        return ChatMemberAdministrator(
            user=make_user(user_id),
            can_be_edited=False,
            is_anonymous=False,
            can_manage_chat=True,
            can_delete_messages=True,
            can_manage_video_chats=True,
            can_restrict_members=can_restrict,
            can_promote_members=True,
            can_change_info=True,
            can_invite_users=True,
            can_post_stories=False,
            can_edit_stories=False,
            can_delete_stories=False,
            can_send_welcome_messages=False,
        )

    return SimpleNamespace(
        id=BOT_ID,
        me=AsyncMock(return_value=make_user(BOT_ID)),
        get_chat_member=AsyncMock(side_effect=get_member),
        restrict_chat_member=AsyncMock(),
        ban_chat_member=AsyncMock(),
        unban_chat_member=AsyncMock(),
        delete_message=AsyncMock(),
        send_message=AsyncMock(),
        set_chat_permissions=AsyncMock(),
    )


class OwnerGroupTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.settings = Settings(
            bot_token="123456:TESTTOKEN",
            owner_id=PRIMARY,
            owner_ids=frozenset({SECOND}),
        )
        self.store = MemoryStore()
        for user_id in (*OWNERS, CHAT_ADMIN, MEMBER):
            await self.store.ensure_user(user_id, None, "Test")
        self.bot = make_bot()
        groupadmin._muted.clear()
        groupadmin._strikes.clear()
        captcha._pending.clear()
        antiraid._recent.clear()

    async def asyncTearDown(self):
        await captcha.stop_loop()
        groupadmin._muted.clear()
        groupadmin._strikes.clear()
        captcha._pending.clear()
        antiraid._recent.clear()

    def middleware_data(self):
        return {"bot": self.bot, "store": self.store, "settings": self.settings}

    async def test_ordinary_chat_member_owners_cannot_be_warned_muted_kicked_or_banned(self):
        self.settings.strike_limit = 1
        for owner in OWNERS:
            self.assertFalse(await groupadmin.is_chat_admin(self.bot, CHAT_ID, owner))
            for action in ("warn", "mute", "kick", "ban"):
                for reply in (False, True):
                    with self.subTest(owner=owner, action=action, reply=reply):
                        bot = make_bot()
                        message = make_message(
                            CHAT_ADMIN,
                            f"/{action}" if reply else f"/{action} {owner}",
                            target_id=owner if reply else None,
                        )
                        with patch.object(self.store, "set_banned", AsyncMock()) as ban:
                            await getattr(groupadmin, f"cmd_{action}")(
                                message, bot, self.settings, self.store
                            )
                            ban.assert_not_awaited()
                        bot.ban_chat_member.assert_not_awaited()
                        bot.restrict_chat_member.assert_not_awaited()
                        bot.delete_message.assert_not_awaited()
                        message.reply.assert_awaited_once()
                        self.assertEqual(groupadmin.strike_count(CHAT_ID, owner), 0)
                        self.assertEqual(groupadmin.mute_seconds_left(CHAT_ID, owner), 0)

    async def test_second_owner_can_moderate_members_without_telegram_admin_status(self):
        self.assertFalse(await groupadmin.is_chat_admin(self.bot, CHAT_ID, SECOND))
        for action in ("warn", "mute", "kick", "ban"):
            with self.subTest(action=action):
                bot = make_bot()
                message = make_message(SECOND, f"/{action}", target_id=MEMBER)
                await getattr(groupadmin, f"cmd_{action}")(
                    message, bot, self.settings, self.store
                )
                if action == "warn":
                    self.assertEqual(groupadmin.strike_count(CHAT_ID, MEMBER), 1)
                elif action == "mute":
                    bot.restrict_chat_member.assert_awaited_once()
                    self.assertGreater(groupadmin.mute_seconds_left(CHAT_ID, MEMBER), 0)
                else:
                    bot.ban_chat_member.assert_awaited_once()
                if action == "ban":
                    self.assertTrue(await self.store.is_banned(MEMBER))
                message.reply.assert_awaited_once()

    async def test_second_owner_still_requires_bot_telegram_rights(self):
        bot = make_bot(can_restrict=False)
        message = make_message(SECOND, "/ban", target_id=MEMBER)
        await groupadmin.cmd_ban(message, bot, self.settings, self.store)
        bot.ban_chat_member.assert_not_awaited()
        self.assertFalse(await self.store.is_banned(MEMBER))
        message.reply.assert_awaited_once()

    async def test_owner_can_clear_another_owners_old_mute(self):
        groupadmin.remember_mute(CHAT_ID, PRIMARY, 600)
        message = make_message(SECOND, "/unmute", target_id=PRIMARY)
        await groupadmin.cmd_unmute(message, self.bot, self.settings, self.store)
        self.bot.restrict_chat_member.assert_awaited_once()
        self.assertEqual(groupadmin.mute_seconds_left(CHAT_ID, PRIMARY), 0)

    async def test_muted_middleware_bypasses_both_owners_legacy_mutes(self):
        for owner in OWNERS:
            with self.subTest(owner=owner):
                groupadmin.remember_mute(CHAT_ID, owner, 600)
                message = make_message(owner)
                handler = AsyncMock(return_value="handled")
                data = self.middleware_data()
                result = await groupadmin.MutedMiddleware()(handler, message, data)
                self.assertEqual(result, "handled")
                handler.assert_awaited_once_with(message, data)
                message.delete.assert_not_awaited()

    async def test_muted_middleware_still_deletes_muted_members_messages(self):
        groupadmin.remember_mute(CHAT_ID, MEMBER, 600)
        message = make_message(MEMBER)
        handler = AsyncMock()
        await groupadmin.MutedMiddleware()(handler, message, self.middleware_data())
        handler.assert_not_awaited()
        message.delete.assert_awaited_once()

    async def test_captcha_join_exempts_both_owners_without_telegram_lookups(self):
        for owner in OWNERS:
            await captcha.on_join(make_join(owner), self.bot, self.store, self.settings)
            self.assertIsNone(await self.store.get_setting(captcha._key(CHAT_ID, owner)))
        self.bot.get_chat_member.assert_not_awaited()
        self.bot.restrict_chat_member.assert_not_awaited()
        self.bot.send_message.assert_not_awaited()
        self.assertFalse(captcha._pending)

    async def test_captcha_still_restricts_ordinary_new_members(self):
        await captcha.on_join(make_join(MEMBER), self.bot, self.store, self.settings)
        self.bot.restrict_chat_member.assert_awaited_once()
        self.assertEqual(
            self.bot.restrict_chat_member.await_args.kwargs["permissions"], captcha.MUTE
        )
        self.assertIsNotNone(await self.store.get_setting(captcha._key(CHAT_ID, MEMBER)))
        self.assertIn((CHAT_ID, MEMBER), captcha._pending)

    async def test_captcha_still_requires_bot_telegram_rights(self):
        bot = make_bot(can_restrict=False)
        await captcha.on_join(make_join(MEMBER), bot, self.store, self.settings)
        bot.restrict_chat_member.assert_not_awaited()
        bot.send_message.assert_not_awaited()
        self.assertFalse(captcha._pending)

    async def test_both_owners_can_toggle_captcha_as_ordinary_chat_members(self):
        for owner in OWNERS:
            with self.subTest(owner=owner):
                await captcha.cmd_captcha(
                    make_message(owner, "/captcha off"), self.bot, self.store, self.settings
                )
                self.assertEqual(await self.store.get_setting(f"capoff:{CHAT_ID}"), "1")
                await captcha.cmd_captcha(
                    make_message(owner, "/captcha on"), self.bot, self.store, self.settings
                )
                self.assertIsNone(await self.store.get_setting(f"capoff:{CHAT_ID}"))
        self.bot.get_chat_member.assert_not_awaited()

    async def test_ordinary_members_cannot_toggle_captcha(self):
        message = make_message(MEMBER, "/captcha off")
        await captcha.cmd_captcha(message, self.bot, self.store, self.settings)
        self.assertIsNone(await self.store.get_setting(f"capoff:{CHAT_ID}"))
        message.answer.assert_awaited_once()

    async def test_pending_captcha_releases_both_owners_and_preserves_their_messages(self):
        for owner in OWNERS:
            with self.subTest(owner=owner):
                key = captcha._key(CHAT_ID, owner)
                await self.store.set_setting(key, str(int(time.time()) - 1))
                captcha._pending.add((CHAT_ID, owner))
                message = make_message(owner)
                handler = AsyncMock(return_value="handled")
                data = self.middleware_data()
                result = await captcha.CaptchaMiddleware()(handler, message, data)
                self.assertEqual(result, "handled")
                handler.assert_awaited_once_with(message, data)
                message.delete.assert_not_awaited()
                self.assertIsNone(await self.store.get_setting(key))
                self.assertNotIn((CHAT_ID, owner), captcha._pending)
        self.assertEqual(self.bot.restrict_chat_member.await_count, len(OWNERS))
        for call in self.bot.restrict_chat_member.await_args_list:
            self.assertIn(call.args[1], OWNERS)
            self.assertEqual(call.kwargs["permissions"], captcha.FULL)
        self.bot.ban_chat_member.assert_not_awaited()

    async def test_captcha_does_not_change_owner_permissions_without_pending_state(self):
        captcha._pending.add((CHAT_ID, MEMBER))
        message = make_message(SECOND)
        handler = AsyncMock()
        await captcha.CaptchaMiddleware()(handler, message, self.middleware_data())
        handler.assert_awaited_once()
        message.delete.assert_not_awaited()
        self.bot.restrict_chat_member.assert_not_awaited()

    async def test_pending_captcha_still_deletes_ordinary_members_messages(self):
        captcha._pending.add((CHAT_ID, MEMBER))
        message = make_message(MEMBER)
        handler = AsyncMock()
        await captcha.CaptchaMiddleware()(handler, message, self.middleware_data())
        handler.assert_not_awaited()
        message.delete.assert_awaited_once()
        self.bot.restrict_chat_member.assert_not_awaited()

    async def test_sweep_rechecks_current_owners_before_future_and_expired_captchas(self):
        self.settings.owner_ids = frozenset()
        now = int(time.time())
        owner_keys = []
        for chat_id, deadline in ((CHAT_ID, now - 60), (CHAT_ID - 1, now + 3600)):
            for owner in OWNERS:
                key = captcha._key(chat_id, owner)
                owner_keys.append(key)
                await self.store.set_setting(key, str(deadline))
                captcha._pending.add((chat_id, owner))
        expired_key = captcha._key(CHAT_ID, MEMBER)
        future_key = captcha._key(CHAT_ID - 1, MEMBER)
        await self.store.set_setting(expired_key, str(now - 60))
        await self.store.set_setting(future_key, str(now + 3600))
        self.settings.owner_ids = frozenset({SECOND})

        self.assertEqual(await captcha.sweep(self.bot, self.store, self.settings), 1)
        self.bot.ban_chat_member.assert_awaited_once_with(CHAT_ID, MEMBER)
        self.bot.unban_chat_member.assert_awaited_once_with(
            CHAT_ID, MEMBER, only_if_banned=True
        )
        self.assertEqual(self.bot.restrict_chat_member.await_count, len(owner_keys))
        for call in self.bot.restrict_chat_member.await_args_list:
            self.assertIn(call.args[1], OWNERS)
            self.assertEqual(call.kwargs["permissions"], captcha.FULL)
        for key in owner_keys:
            self.assertIsNone(await self.store.get_setting(key))
        self.assertIsNone(await self.store.get_setting(expired_key))
        self.assertIsNotNone(await self.store.get_setting(future_key))
        self.assertEqual(captcha._pending, {(CHAT_ID - 1, MEMBER)})

    async def test_sweep_keeps_the_existing_two_argument_api(self):
        await self.store.set_setting(captcha._key(CHAT_ID, MEMBER), "1")
        self.assertEqual(await captcha.sweep(self.bot, self.store), 1)
        self.bot.ban_chat_member.assert_awaited_once_with(CHAT_ID, MEMBER)

    async def test_captcha_start_loop_passes_optional_settings_to_sweep(self):
        for settings in (None, self.settings):
            with self.subTest(with_settings=settings is not None):
                with patch("captcha.sweep", AsyncMock(side_effect=asyncio.CancelledError)) as sweep:
                    if settings is None:
                        captcha.start_loop(self.bot, self.store)
                    else:
                        captcha.start_loop(self.bot, self.store, settings)
                    with self.assertRaises(asyncio.CancelledError):
                        await captcha._task
                    sweep.assert_awaited_once_with(self.bot, self.store, settings)
                    await captcha.stop_loop()

    async def test_active_antiraid_does_not_kick_either_owner(self):
        await self.store.set_setting(f"raid:{CHAT_ID}", str(int(time.time()) + 600))
        for owner in OWNERS:
            await antiraid.on_join(make_join(owner), self.bot, self.store, self.settings)
        self.bot.ban_chat_member.assert_not_awaited()
        self.bot.unban_chat_member.assert_not_awaited()
        self.assertNotIn(CHAT_ID, antiraid._recent)

    async def test_owner_joins_do_not_count_toward_the_antiraid_threshold(self):
        self.settings.raid_threshold = 2
        antiraid._recent[CHAT_ID].append(time.monotonic())
        before = list(antiraid._recent[CHAT_ID])
        with patch("antiraid.engage", AsyncMock()) as engage:
            for owner in OWNERS:
                await antiraid.on_join(make_join(owner), self.bot, self.store, self.settings)
            engage.assert_not_awaited()
        self.assertEqual(list(antiraid._recent[CHAT_ID]), before)

    async def test_active_antiraid_still_kicks_ordinary_new_members(self):
        await self.store.set_setting(f"raid:{CHAT_ID}", str(int(time.time()) + 600))
        await antiraid.on_join(make_join(MEMBER), self.bot, self.store, self.settings)
        self.bot.ban_chat_member.assert_awaited_once_with(CHAT_ID, MEMBER)
        self.bot.unban_chat_member.assert_awaited_once_with(
            CHAT_ID, MEMBER, only_if_banned=True
        )


if __name__ == "__main__":
    unittest.main()
