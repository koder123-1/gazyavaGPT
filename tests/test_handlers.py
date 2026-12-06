"""Тесты быстрых ответов и таймаута ИИ."""

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command
from aiogram.methods import SendMessage
from aiogram.types import Chat, Message, Update, User

from config import Settings
from handlers import answer_with_ai, cabinet_webapp_kb, cmd_ai, on_text, send_answer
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
        self.assertTrue(message.reply.await_args.args[0])


class TranslationTests(unittest.TestCase):
    def test_new_keys_cover_all_languages(self):
        for key in ("chat.greeting", "chat.how_are_you", "err.ai_timeout"):
            for lang in LANGS:
                with self.subTest(key=key, lang=lang):
                    self.assertTrue(TR[key][lang])


class GroupAnswerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.settings = Settings(
            bot_token="123456:TESTTOKEN",
            base_url="https://example.com",
            default_lang="ru",
            aliases=("газява", "газик"),
        )
        self.bot = Bot(self.settings.bot_token)
        self.bot._me = User(id=self.bot.id, is_bot=True, first_name="Газява", username="gazyavagptbot")
        self.store, self.ai = FakeStore(), make_ai()
        self.dispatcher = Dispatcher(settings=self.settings, store=self.store, ai=self.ai, images=SimpleNamespace())
        router = Router()
        router.message.register(cmd_ai, Command("ai"))
        router.message.register(on_text, F.text)
        self.dispatcher.include_router(router)

    async def asyncTearDown(self):
        await self.dispatcher.storage.close()
        await self.bot.session.close()

    def message(self, text, *, chat_type="supergroup", topic=None, reply_to=None):
        return Message(
            message_id=101,
            date=datetime.now(timezone.utc),
            chat=Chat(id=42 if chat_type == "private" else -100123, type=chat_type),
            from_user=User(id=42, is_bot=False, first_name="Участник"),
            text=text,
            message_thread_id=topic,
            is_topic_message=topic is not None,
            reply_to_message=reply_to,
        ).as_(self.bot)

    async def dispatch(self, message):
        calls = []

        async def request(bot, method, timeout=None):
            if isinstance(method, SendMessage):
                # Telegram отвергает всю отправку, если web_app кнопка
                # прикреплена в группе. В тесте моделируем это ограничение.
                if method.chat_id < 0 and method.reply_markup:
                    for row in method.reply_markup.inline_keyboard:
                        if any(button.web_app for button in row):
                            raise TelegramBadRequest(method=method, message="BUTTON_TYPE_INVALID")
                calls.append(method)
                return message
            return True

        with patch.object(self.bot.session, "make_request", AsyncMock(side_effect=request)), patch("handlers.gamification.on_answer", AsyncMock(return_value={})):
            await self.dispatcher.feed_update(self.bot, Update(update_id=1, message=message))
        return calls

    async def test_group_supergroup_and_topic_receive_the_answer(self):
        for chat_type, topic in (("group", None), ("supergroup", None), ("supergroup", 77)):
            with self.subTest(chat_type=chat_type, topic=topic):
                calls = await self.dispatch(self.message("/ai почему небо голубое", chat_type=chat_type, topic=topic))
                self.assertEqual(len(calls), 1)
                self.assertIn("Ответ ИИ", calls[0].text)
                self.assertEqual(calls[0].chat_id, -100123)
                self.assertEqual(calls[0].message_thread_id, topic)
                self.assertEqual(calls[0].reply_parameters.message_id, 101)
                self.assertIsNone(calls[0].reply_markup)

    async def test_alias_mention_and_reply_address_the_bot(self):
        replied = self.message("Предыдущий ответ").model_copy(update={"from_user": self.bot._me})
        for text, reply_to in (("Газява, объясни радугу", None), ("@gazyavagptbot объясни радугу", None), ("объясни подробнее", replied)):
            with self.subTest(text=text):
                calls = await self.dispatch(self.message(text, reply_to=reply_to, topic=77))
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0].message_thread_id, 77)

    async def test_unaddressed_chat_and_other_bots_commands_are_ignored(self):
        for text in ("привет всем", "/ai@anotherbot вопрос"):
            with self.subTest(text=text):
                self.assertEqual(await self.dispatch(self.message(text)), [])
        self.ai.reply.assert_not_awaited()

    async def test_private_chat_keeps_the_miniapp_button(self):
        calls = await self.dispatch(self.message("объясни радугу", chat_type="private"))
        self.assertEqual(len(calls), 1)
        button = calls[0].reply_markup.inline_keyboard[0][0]
        self.assertEqual(button.web_app.url, "https://example.com/app?answer=1")

    async def test_webapp_keyboard_is_only_for_private_chats(self):
        self.assertIsNotNone(cabinet_webapp_kb(self.settings, "ru", 1))
        for chat_type in ("group", "supergroup", "channel"):
            self.assertIsNone(cabinet_webapp_kb(self.settings, "ru", 1, chat_type=chat_type))

    async def test_invalid_keyboard_is_removed_from_delivery_retry(self):
        message = self.message("вопрос", topic=77)
        invalid = cabinet_webapp_kb(self.settings, "ru", 1)
        method = SendMessage(chat_id=message.chat.id, text="answer")
        error = TelegramBadRequest(method=method, message="BUTTON_TYPE_INVALID")
        with patch.object(Message, "reply", AsyncMock(side_effect=[error, error, message])) as reply:
            await send_answer(message, "Ответ", keyboard=invalid)
        self.assertEqual(reply.await_count, 3)
        self.assertNotIn("reply_markup", reply.await_args.kwargs)

    async def test_deleted_question_falls_back_to_same_topic_without_keyboard(self):
        message = self.message("вопрос", topic=77)
        error = TelegramBadRequest(method=SendMessage(chat_id=-100123, text="answer"), message="message to be replied not found")
        with patch.object(Message, "reply", AsyncMock(side_effect=error)), patch.object(self.bot.session, "make_request", AsyncMock(return_value=message)) as request:
            await send_answer(message, "Ответ")
        sent = request.await_args.args[1]
        self.assertEqual(sent.chat_id, -100123)
        self.assertEqual(sent.message_thread_id, 77)
        self.assertIsNone(sent.reply_parameters)
        self.assertIsNone(sent.reply_markup)

    async def test_final_delivery_error_is_not_reported_as_success(self):
        message = self.message("вопрос")
        method = SendMessage(chat_id=-100123, text="answer")
        bad_request = TelegramBadRequest(method=method, message="message to be replied not found")
        forbidden = TelegramForbiddenError(method=method, message="bot was kicked")
        with patch.object(Message, "reply", AsyncMock(side_effect=bad_request)), patch.object(Message, "answer", AsyncMock(side_effect=forbidden)):
            with self.assertRaises(TelegramForbiddenError):
                await send_answer(message, "Ответ")


if __name__ == "__main__":
    unittest.main()
