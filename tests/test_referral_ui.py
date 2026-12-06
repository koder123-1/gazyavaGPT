"""Offline referral configuration, wording, and notification integration checks."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import handlers
import subscription
from config import Settings, load_settings
from i18n import LANGS, TR, t


class ReferralSettingsTests(unittest.TestCase):
    def settings_from(self, **env):
        with patch.dict(os.environ, {"BOT_TOKEN": "123456:OFFLINE", **env}, clear=True):
            with patch("config._load_dotenv"):
                return load_settings()

    def test_default_and_configured_rewards_preserve_cents(self):
        self.assertEqual(Settings(bot_token="offline").invite_reward, 2500)
        loaded = self.settings_from()
        self.assertEqual(loaded.invite_reward, 2500)
        self.assertEqual(loaded.invited_reward, 3)
        for value, expected in (("2500", 2500), ("5", 5), ("0", 0), ("-1", 0), ("1000001", 1_000_000)):
            with self.subTest(value=value):
                self.assertEqual(self.settings_from(INVITE_REWARD=value).invite_reward, expected)

    def test_only_explicit_cloudflare_header_is_accepted(self):
        self.assertEqual(Settings(bot_token="offline").referral_ip_header, "")
        self.assertEqual(self.settings_from().referral_ip_header, "")
        for raw, expected in (
            ("", ""), ("  CF-Connecting-IP  ", "cf-connecting-ip"),
            ("x-forwarded-for", ""), ("x-real-ip", ""),
            ("cf-connecting-ip,x-forwarded-for", ""),
            ("cf-connecting-ip\r\nx-test: spoofed", ""),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(self.settings_from(REFERRAL_IP_HEADER=raw).referral_ip_header, expected)

    def test_referral_messages_are_translated_and_format_status(self):
        for lang in LANGS:
            with self.subTest(lang=lang):
                for key in ("invite.card", "invite.pending", "invite.network_warning", "invite.welcome"):
                    self.assertTrue(TR[key][lang])
                self.assertIn("$25.00", t(lang, "invite.pending"))
                self.assertIn("Telegram", t(lang, "invite.pending"))
                self.assertIn("IP", t(lang, "invite.pending"))
                warning = t(lang, "invite.network_warning", count=2)
                self.assertIn("2", warning)
                self.assertNotIn("{count}", warning)


class ReferralBotUITests(unittest.IsolatedAsyncioTestCase):
    async def test_invite_card_has_reward_activation_and_cabinet_button(self):
        settings = Settings(bot_token="123456:OFFLINE", base_url="https://example.invalid/")
        store = SimpleNamespace(
            referral_count=AsyncMock(return_value=7),
            wallet_balance=AsyncMock(return_value=5000),
        )
        for lang in LANGS:
            with self.subTest(lang=lang):
                text, keyboard = await handlers.invite_view(store, settings, 42, lang, "offline_bot")
                for value in ("$25.00", "$50.00", "$0.03", "Telegram", "IP", "24"):
                    self.assertIn(value, text)
                self.assertNotRegex(text, r"\{[a-z_]+\}")
                self.assertEqual(keyboard.inline_keyboard[0][0].web_app.url, "https://example.invalid/app")
                self.assertIn("start%3Dref_42", keyboard.inline_keyboard[1][0].url)

        settings.base_url = ""
        _, keyboard = await handlers.invite_view(store, settings, 42, "en", "offline_bot")
        self.assertFalse(any(button.web_app for row in keyboard.inline_keyboard for button in row))

    async def test_start_does_not_duplicate_growth_award_notification(self):
        user = SimpleNamespace(id=42, username="offline", first_name="Offline")
        message = SimpleNamespace(
            from_user=user, chat=SimpleNamespace(type="private"),
            text="/start", answer=AsyncMock(),
        )
        store = SimpleNamespace(ensure_user=AsyncMock(), get_lang=AsyncMock(return_value="en"))
        settings = Settings(bot_token="123456:OFFLINE")
        with (
            patch("handlers._accept_referral", AsyncMock(return_value=True)) as accept,
            patch("handlers.send_welcome", AsyncMock()) as welcome,
            patch("handlers.share.take_pending", AsyncMock(return_value=0)),
        ):
            await handlers.cmd_start(message, store, settings)
        accept.assert_awaited_once()
        welcome.assert_awaited_once()
        message.answer.assert_not_awaited()

    async def test_subscription_does_not_duplicate_growth_award_notification(self):
        user = SimpleNamespace(id=42, username="offline", first_name="Offline")
        message = SimpleNamespace(chat=SimpleNamespace(type="private"), answer=AsyncMock())
        call = SimpleNamespace(from_user=user, message=message, answer=AsyncMock())
        store = SimpleNamespace(get_lang=AsyncMock(return_value="en"))
        settings = Settings(bot_token="123456:OFFLINE")
        bot = SimpleNamespace()
        with (
            patch("subscription.current_channel", AsyncMock(return_value=("channel", "https://example.invalid"))),
            patch("subscription.membership", AsyncMock(return_value=subscription.SUBSCRIBED)),
            patch("subscription.process_pending", AsyncMock(return_value=True)) as pending,
            patch("subscription.take_pending_leak", AsyncMock(return_value=0)),
            patch("handlers.send_welcome", AsyncMock()) as welcome,
        ):
            await subscription.check_subscription(call, bot, store, settings)
        pending.assert_awaited_once_with(bot, store, settings, user)
        welcome.assert_awaited_once()
        message.answer.assert_not_awaited()


if __name__ == "__main__":
    unittest.main(verbosity=2)
