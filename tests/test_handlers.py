"""Тесты быстрых ответов и таймаута ИИ."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from config import Settings
from handlers import answer_with_ai
from i18n import LANGS, TR


class FakeStore:
    def __init__(self):
        self.consumed = 0
        self.refunded = 0

    async def get_lang(self, user_id):
        return "ru"

    async def ensure_user(self, *args):
        return None

    async def get_role(self, user_id):
        return None

    async def is_banned(self, user_id):
        return False

    async def all_settings(self):
        return {}

    async def get_setting(self, key):
        return None

    async def remaining(self, user_id, limit):
        return 10

    async def get_style(self, user_id):
        return "teacher"

    async def history(self, user_id, limit):
        return []

    async def get_model(self, user_id):
        return None

    async def try_consume(self, user_id, limit):
        self.consumed += 1
        return "free"

    async def refund_consume(self, user_id, reserved="free"):
        self.refunded += 1

    async def xp(self, user_id):
        return 0

    async def add_exchange(self, *args, **kwargs):
        return None

    async def add_exchange_record(self, *args, **kwargs):
        return 1


def make_message(text):
    return SimpleNamespace(
        text=text,
        from_user=SimpleNamespace(id=42, username="user", first_name="Юзер"),
        chat=SimpleNamespace(id=42, type="private"),
        reply_to_message=None,
        reply=AsyncMock(),
    )


def make_ai(*, side_effect=None):
    return SimpleNamespace(
        configured=True,
        use_provider=AsyncMock(),
        reply=AsyncMock(side_effect=side_effect) if side_effect else AsyncMock(return_value="Ответ ИИ"),
    )


class AnswerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings = Settings(bot_token="123456:TESTTOKEN", default_lang="ru")
        self.bot = SimpleNamespace(send_chat_action=AsyncMock())

    async def test_greeting_is_instant_and_free(self):
        for text in ("привет", "Газява привет", "Привіт", "Вітаю", "hello", "как дела", "Газява как дела", "how are you"):
            with self.subTest(text=text):
                store, ai, message = FakeStore(), make_ai(), make_message(text)
                # «Газява …» в личке приходит как есть — обращение режет
                # addressed_text, но ядро получает уже очищенный текст.
                question = text[len("Газява "):] if text.startswith("Газява ") else text
                await answer_with_ai(
                    message,
                    bot=self.bot,
                    store=store,
                    settings=self.settings,
                    ai=ai,
                    question=question,
                )
                self.assertEqual(store.consumed, 0)
                ai.reply.assert_not_awaited()
                self.assertTrue(message.reply.await_args.args[0])

    async def test_timeout_refunds_and_answers(self):
        store, ai, message = FakeStore(), make_ai(side_effect=TimeoutError()), make_message("расскажи про webhook")
        await answer_with_ai(
            message,
            bot=self.bot,
            store=store,
            settings=self.settings,
            ai=ai,
            question="расскажи про webhook",
        )
        self.assertEqual(store.refunded, 1)
        self.assertIn("долго", message.reply.await_args.args[0])


class TranslationTests(unittest.TestCase):
    def test_new_keys_cover_all_languages(self):
        for key in ("chat.greeting", "chat.how_are_you", "err.ai_timeout"):
            for lang in LANGS:
                with self.subTest(key=key, lang=lang):
                    self.assertTrue(TR[key][lang])


if __name__ == "__main__":
    unittest.main()
