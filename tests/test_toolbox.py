"""Проверки новых утилит: без сети, только чистые функции."""

import unittest
from datetime import timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from config import Settings
from i18n import LANGS, TR
from toolbox import (
    _ToolError,
    cmd_email,
    cmd_ideas,
    cmd_outline,
    cmd_plan,
    cmd_proofread,
    cmd_rewrite,
    color_png,
    color_to_hsl,
    convert_units,
    digest_text,
    format_integer,
    format_measure,
    format_moment,
    parse_base_spec,
    parse_color,
    parse_convert_args,
    parse_integer,
    parse_moment,
    qr_png,
    url_decode,
    url_encode,
)


class UnitTests(unittest.TestCase):
    def test_length_and_mass(self):
        value, source, target = convert_units(10, "km", "mi")
        self.assertAlmostEqual(value, 6.213711922, places=6)
        self.assertEqual((source, target), ("km", "mi"))
        self.assertAlmostEqual(convert_units(1, "kg", "lb")[0], 2.204622622, places=6)
        self.assertAlmostEqual(convert_units(1, "миля", "км")[0], 1.609344, places=6)

    def test_temperature_and_data(self):
        self.assertAlmostEqual(convert_units(100, "C", "F")[0], 212.0)
        self.assertAlmostEqual(convert_units(32, "F", "C")[0], 0.0)
        self.assertAlmostEqual(convert_units(273.15, "K", "C")[0], 0.0)
        self.assertAlmostEqual(convert_units(1, "GB", "MB")[0], 1000.0)
        self.assertAlmostEqual(convert_units(1, "GiB", "MiB")[0], 1024.0)

    def test_aliases_and_errors(self):
        self.assertAlmostEqual(convert_units(1, "км", "м")[0], 1000.0)
        with self.assertRaises(_ToolError):
            convert_units(1, "km", "kg")
        with self.assertRaises(_ToolError):
            convert_units(1, "nope", "m")

    def test_arguments_and_formatting(self):
        self.assertEqual(parse_convert_args("10,5 km to mi"), (10.5, "km", "mi"))
        self.assertIsNone(parse_convert_args("10 km"))
        self.assertEqual(format_measure(6.213711922), "6.21371192")
        self.assertEqual(format_measure(1000.0), "1000")


class DateTests(unittest.TestCase):
    def test_unix_and_iso(self):
        utc, local, timestamp, iso = format_moment(parse_moment("1700000000"))
        self.assertEqual(utc, "14.11.2023 22:13:20")
        self.assertEqual(local, "15.11.2023 01:13:20")
        self.assertEqual(timestamp, "1700000000")
        self.assertEqual(iso, "2023-11-14T22:13:20Z")
        self.assertEqual(parse_moment("2026-11-29").tzinfo, timezone.utc)

    def test_european_date(self):
        utc, local, _, _ = format_moment(parse_moment("29.11.2026 15:30"))
        self.assertEqual(utc, "29.11.2026 15:30:00")
        self.assertEqual(local, "29.11.2026 18:30:00")
        with self.assertRaises(_ToolError):
            parse_moment("not-a-date")


class ColorTests(unittest.TestCase):
    def test_parse_forms(self):
        self.assertEqual(parse_color("#FF8800"), (255, 136, 0))
        self.assertEqual(parse_color("#f80"), (255, 136, 0))
        self.assertEqual(parse_color("255 136 0"), (255, 136, 0))
        self.assertEqual(parse_color("rgb(255, 136, 0)"), (255, 136, 0))
        self.assertIsNone(parse_color("#GGGGGG"))
        self.assertIsNone(parse_color("300 0 0"))

    def test_hsl_and_png(self):
        self.assertEqual(color_to_hsl((255, 0, 0)), (0, 100, 50))
        self.assertEqual(color_to_hsl((255, 255, 255)), (0, 0, 100))
        self.assertTrue(color_png((255, 136, 0)).startswith(b"\x89PNG"))


class BaseTests(unittest.TestCase):
    def test_bases(self):
        self.assertEqual(parse_integer("ff", 16), 255)
        self.assertEqual(parse_integer("0b1010"), 10)
        self.assertEqual(format_integer(255, 16), "FF")
        self.assertEqual(format_integer(-10, 2), "-1010")
        self.assertEqual(parse_base_spec("hex"), 16)
        self.assertEqual(parse_base_spec("36"), 36)
        self.assertIsNone(parse_base_spec("37"))
        with self.assertRaises(_ToolError):
            parse_integer("2", 2)


class EncodingTests(unittest.TestCase):
    def test_url_and_hash(self):
        self.assertEqual(url_encode("hello world"), "hello+world")
        self.assertEqual(url_decode("hello%20world"), "hello world")
        self.assertEqual(url_decode("%D0%BF%D1%80%D0%B8%D0%B2%D0%B5%D1%82"), "привет")
        with self.assertRaises(_ToolError):
            url_decode("bad%2")
        self.assertEqual(digest_text("test", "md5")[1], "098f6bcd4621d373cade4e832627b4f6")

    def test_qr_png(self):
        self.assertTrue(qr_png("https://example.com").startswith(b"\x89PNG"))


class AiCommandTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.settings = Settings(bot_token="123456:TESTTOKEN", default_lang="ru")
        self.store = SimpleNamespace(get_lang=AsyncMock(return_value="ru"))
        self.ai = object()
        self.message = SimpleNamespace(
            text="",
            from_user=SimpleNamespace(id=42),
            reply_to_message=None,
            reply=AsyncMock(),
        )

    async def test_each_command_uses_ai_without_history(self):
        commands = (
            (cmd_rewrite, "rewrite"),
            (cmd_proofread, "proofread"),
            (cmd_email, "email"),
            (cmd_plan, "plan"),
            (cmd_ideas, "ideas"),
            (cmd_outline, "outline"),
        )
        for handler, kind in commands:
            with self.subTest(kind=kind), patch(
                "handlers.answer_with_ai", AsyncMock()
            ) as answer:
                self.message.text = f"/{kind} тестовый текст"
                await handler(self.message, object(), self.store, self.settings, self.ai)
                answer.assert_awaited_once()
                kwargs = answer.await_args.kwargs
                self.assertEqual(kwargs["kind"], kind)
                self.assertEqual(kwargs["question"], "тестовый текст")
                self.assertFalse(kwargs["use_history"])

    async def test_missing_text_shows_help(self):
        self.message.text = "/rewrite"
        with patch("handlers.answer_with_ai", AsyncMock()) as answer:
            await cmd_rewrite(self.message, object(), self.store, self.settings, self.ai)
            answer.assert_not_awaited()
            self.message.reply.assert_awaited_once()


class TranslationsTests(unittest.TestCase):
    def test_new_keys_cover_all_languages(self):
        keys = {
            "tool.convert.help", "tool.convert.result", "tool.convert.bad",
            "tool.date.help", "tool.date.result", "tool.date.bad", "date.zone",
            "tool.color.help", "tool.color.result",
            "tool.qr.help", "tool.qr.caption", "tool.qr.long", "tool.qr.bad",
            "tool.base.help", "tool.base.result", "tool.base.converted", "tool.base.bad",
            "tool.url.help", "tool.url.encoded", "tool.url.decoded", "tool.url.bad",
            "tool.rewrite.help", "tool.proofread.help", "tool.email.help",
            "tool.plan.help", "tool.ideas.help", "tool.outline.help",
            "hash.result",
        }
        for key in keys:
            with self.subTest(key=key):
                self.assertEqual(set(TR[key]), set(LANGS))


if __name__ == "__main__":
    unittest.main()