"""Тесты настроек чата: просьбы обычным языком и фильтры мата/ссылок."""

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import Chat, Message, User
from config import Settings
from moderation import (
    LINKS_OFF_PREFIX,
    MAT_OFF_PREFIX,
    ChatSettingsRequest,
    SpamMiddleware,
    _links_off,
    on_chat_settings_request,
    parse_chat_settings,
)


class FakeStore:
    def __init__(self, values=None):
        self.values = dict(values or {})

    async def get_setting(self, key):
        return self.values.get(key)

    async def set_setting(self, key, value):
        self.values[key] = value

    async def delete_setting(self, key):
        self.values.pop(key, None)

    async def get_lang(self, user_id):
        return "ru"

    async def get_role(self, user_id):
        return None

    async def is_banned(self, user_id):
        return False


def make_message(text="", chat_type="group", chat_id=-1001, user_id=42, is_bot=False):
    return SimpleNamespace(
        text=text,
        caption=None,
        chat=SimpleNamespace(type=chat_type, id=chat_id),
        from_user=SimpleNamespace(
            id=user_id, is_bot=is_bot, first_name="Админ", username="admin"
        ),
        reply_to_message=None,
        reply=AsyncMock(),
        answer=AsyncMock(),
        delete=AsyncMock(),
    )


def make_bot(status="administrator"):
    bot = SimpleNamespace(
        id=999,
        me=AsyncMock(return_value=SimpleNamespace(id=999, username="gazyavaGPT")),
        get_chat_member=AsyncMock(return_value=SimpleNamespace(status=status)),
        send_message=AsyncMock(),
    )
    return bot


class ParserTests(unittest.TestCase):
    def test_russian_phrases(self):
        cases = {
            "отключи мат": ("allow", "mat"),
            "разреши мат": ("allow", "mat"),
            "выключи мат": ("allow", "mat"),
            "запрети мат": ("forbid", "mat"),
            "включи мат": ("forbid", "mat"),
            "разреши ссылки": ("allow", "links"),
            "запрети ссылки": ("forbid", "links"),
            "отключи фильтр ссылок": ("allow", "links"),
            "включи фильтр мата": ("forbid", "mat"),
            "пожалуйста, убери мат": ("allow", "mat"),
            "не блокируй ссылки": ("allow", "links"),
            "статус": ("status", None),
            "как настройки чата": ("status", None),
            "сброс": ("reset", None),
            "сбросить настройки": ("reset", None),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_chat_settings(text), expected)

    def test_other_languages(self):
        cases = {
            "дозволь посилання": ("allow", "links"),
            "заборонь мат": ("forbid", "mat"),
            "вимкни мат": ("allow", "mat"),
            "дазвол спасылкі": ("allow", "links"),
            "забарані мат": ("forbid", "mat"),
            "выключы спасылкі": ("allow", "links"),
            "allow links": ("allow", "links"),
            "forbid swearing": ("forbid", "mat"),
            "status": ("status", None),
            "reset": ("reset", None),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_chat_settings(text), expected)

    def test_ordinary_text_is_not_a_setting(self):
        for text in (
            "как дела",
            "расскажи про мат",
            "включи мат и напиши стихи",
            "газява",
            "",
        ):
            with self.subTest(text=text):
                self.assertIsNone(parse_chat_settings(text))


class SettingsFilterTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_addressed_setting_requests_match(self):
        settings = Settings(
            bot_token="123456:TESTTOKEN",
            default_lang="ru",
            aliases=("газява", "gazyava"),
        )
        store = FakeStore()
        bot = make_bot()
        check = ChatSettingsRequest()
        for text, expected in (
            ("Газява, отключи мат", ("allow", "mat")),
            ("@gazyavaGPT разреши ссылки", ("allow", "links")),
        ):
            with self.subTest(text=text):
                message = make_message(text)
                result = await check(message, bot, settings, store)
                self.assertEqual(result, {"chat_settings_request": expected})
        for text in ("Газява, как дела?", "просто текст в чате", "/links off"):
            with self.subTest(text=text):
                self.assertIsNone(await check(make_message(text), bot, settings, store))


class SettingsHandlerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.settings = Settings(bot_token="123456:TESTTOKEN", default_lang="ru")
        self.store = FakeStore()
        self.bot = make_bot()
        self.message = make_message("Газява, разреши ссылки")

    async def test_allow_and_forbid_write_per_chat_keys(self):
        await on_chat_settings_request(
            self.message, self.bot, self.store, self.settings, ("allow", "links")
        )
        self.assertEqual(self.store.values.get(f"{LINKS_OFF_PREFIX}-1001"), "1")
        self.assertIn("разрешены", self.message.reply.await_args.args[0])

        await on_chat_settings_request(
            self.message, self.bot, self.store, self.settings, ("forbid", "mat")
        )
        self.assertNotIn(f"{MAT_OFF_PREFIX}-1001", self.store.values)
        self.assertIn("запрещён", self.message.reply.await_args.args[0])

    async def test_status_and_reset(self):
        await on_chat_settings_request(
            self.message, self.bot, self.store, self.settings, ("status", None)
        )
        status = self.message.reply.await_args.args[0]
        self.assertIn("Настройки чата", status)

        self.store.values[f"{MAT_OFF_PREFIX}-1001"] = "1"
        await on_chat_settings_request(
            self.message, self.bot, self.store, self.settings, ("reset", None)
        )
        self.assertNotIn(f"{MAT_OFF_PREFIX}-1001", self.store.values)
        self.assertIn("сброшены", self.message.reply.await_args.args[0])

    async def test_non_admin_cannot_change_settings(self):
        bot = make_bot(status="member")
        await on_chat_settings_request(
            self.message, bot, self.store, self.settings, ("allow", "links")
        )
        self.assertFalse(self.store.values)
        self.assertIn("админ", self.message.reply.await_args.args[0])


class SpamFilterTests(unittest.IsolatedAsyncioTestCase):
    def make_message(self):
        message = Message(
            message_id=1,
            date=datetime.now(timezone.utc),
            chat=Chat(id=-1001, type="group"),
            from_user=User(id=42, is_bot=False, first_name="Участник"),
            text="https://t.me/example",
        )
        # Aiogram-объекты заморожены: подменяем метод удаления через object.
        object.__setattr__(message, "delete", AsyncMock())
        return message

    async def test_links_off_in_chat_lets_links_through(self):
        settings = Settings(bot_token="123456:TESTTOKEN", default_lang="ru")
        bot = make_bot(status="member")
        message = self.make_message()
        handler = AsyncMock()
        store = FakeStore({f"{LINKS_OFF_PREFIX}-1001": "1"})
        self.assertTrue(await _links_off(store, message.chat.id))

        await SpamMiddleware(settings)(handler, message, {"bot": bot, "store": store})
        handler.assert_awaited_once()
        message.delete.assert_not_awaited()

    async def test_links_on_by_default_deletes_message(self):
        settings = Settings(bot_token="123456:TESTTOKEN", default_lang="ru")
        bot = make_bot(status="member")
        message = self.make_message()
        handler = AsyncMock()
        await SpamMiddleware(settings)(handler, message, {"bot": bot, "store": FakeStore()})
        handler.assert_not_awaited()
        message.delete.assert_awaited_once()


class PrivacyWarningTests(unittest.TestCase):
    def test_translation_covers_all_languages(self):
        from i18n import LANGS, TR

        for lang in LANGS:
            with self.subTest(lang=lang):
                self.assertTrue(TR["group.privacy"][lang])


if __name__ == "__main__":
    unittest.main()
