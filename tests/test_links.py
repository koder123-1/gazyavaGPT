"""Запуск без pytest: python -m unittest discover -s tests -v."""

import asyncio
import base64
import html
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import aiohttp

import links
from ai import AIClient
from config import Settings
from formatting import humanize_answer, to_telegram_html
from i18n import LANGS, TR, t


def preview(title="Новости", count="12.5K"):
    return (
        f'<meta property="og:title" content="{html.escape(title)}">'
        f'<span class="counter_value">{count}</span>'
        '<span class="counter_type">subscribers</span>'
    )


class IntentTests(unittest.TestCase):
    def test_link_requests(self):
        for text in (
            "дай популярный канал с новостями", "скинь сылку на сайт Python",
            "популярные каналы с мемами", "Найди сайт для создания презентаций",
            "где скачать Blender", "дай ссылку", "мне нужен новостной канал",
            "порадь канал з новинами", "знайдзі канал з навінамі",
            "Give me a popular Telegram channel with news", "Find the official Python website",
        ):
            with self.subTest(text=text):
                self.assertTrue(links.wants_links(text))

    def test_ordinary_questions_do_not_search(self):
        for text in (
            "привет", "реши 2 + 2", "угадай число", "Что такое Telegram?",
            "как создать канал", "How to create a website", "напиши HTML сайт",
            "дай код сайта", "найди ошибку в ссылке", "переведи слово channel",
            "объясни как работает сайт", "дай совет по настройке роутера",
        ):
            with self.subTest(text=text):
                self.assertFalse(links.wants_links(text))

    def test_topic_and_relevance(self):
        self.assertEqual(links.topic_of("дай популярный канал с новостями"), "новостями")
        self.assertTrue(links._relevant("Python.org", "", "https://python.org", "официальный python"))
        self.assertFalse(links._relevant("Block Blast", "game", "https://game.example", "официальный python"))
        self.assertFalse(links._relevant("Новости", "Москвы", "https://t.me/test", "новости Минска"))

    def test_channel_url_boundaries(self):
        self.assertEqual(links.channel_username("https://t.me/s/rbc_news/123?before=12"), "rbc_news")
        for url in ("https://t.me.evil.test/news", "https://t.me/share/url", "https://t.me/+private", "https://t.me/c/123/456", "https://t.me/@invalid"):
            with self.subTest(url=url):
                self.assertEqual(links.channel_username(url), "")

    def test_only_public_http_urls(self):
        for url in ("file:///secret", "http://127.0.0.1/", "http://169.254.169.254/", "http://[::1]/", "http://10.0.0.1/", "http://localhost/", "https://user:secret@example.com/", "https://example.com:9000/"):
            with self.subTest(url=url):
                self.assertEqual(links._clean_url(url), "")
        self.assertEqual(links._clean_url("https://example.com/?utm_source=a&x=1&x=2"), "https://example.com/?x=1&x=2")


class ParserTests(unittest.TestCase):
    def test_ddg_redirect_and_missing_snippet(self):
        body = (
            '<a href="//duckduckgo.com/l/?uddg=https%3A%2F%2Ft.me%2Fnews_test&amp;rut=x" class="result-link">News &amp; More</a>'
            '<td class="result-snippet">Daily <b>news</b></td>'
            '<a href="https://python.org/" class="result-link">Python</a>'
        )
        self.assertEqual(links.parse_ddg(body), [("https://t.me/news_test", "News & More", "Daily news"), ("https://python.org/", "Python", "")])

    def test_bing_redirect(self):
        token = base64.urlsafe_b64encode(b"https://python.org/").decode().rstrip("=")
        body = f'<li class="b_algo"><h2><a href="https://www.bing.com/ck/a?u=a1{token}">Python</a></h2><p>Official</p></li>'
        self.assertEqual(links.parse_bing(body), [("https://python.org/", "Python", "Official")])

    def test_counts(self):
        for raw, expected in (("9.85M", 9850000), ("1,2 тыс.", 1200), ("150 000", 150000), ("1,551,922", 1551922), ("12,345", 12345), ("2.5K", 2500)):
            with self.subTest(raw=raw):
                self.assertEqual(links.parse_count(raw), expected)

    def test_only_subscriber_pages_are_channels(self):
        self.assertEqual(links.parse_preview(preview()), ("Новости", 12500))
        for body in ('<meta property="og:title" content="User"><div class="tgme_page_title">Contact</div>', preview().replace("subscribers", "members"), preview(count="0")):
            self.assertIsNone(links.parse_preview(body))

    def test_all_languages(self):
        for key in ("links.channels", "links.sites", "links.subs", "links.empty", "links.topic"):
            self.assertEqual(set(TR[key]), set(LANGS))

    def test_url_survives_formatting_and_remains_clickable(self):
        for url in ("https://t.me/rbc_news", "https://t.me/a__test__channel", "https://example.org/a_b?q=x_1&v=2"):
            with self.subTest(url=url):
                answer = links.render_block([links.Link(url, "Example", channel=True)])
                plain = humanize_answer(answer)
                self.assertIn(url, plain)
                rendered = to_telegram_html(plain)
                self.assertIn(f'href="{html.escape(url, quote=True)}"', rendered)
                self.assertNotIn("<code>" + html.escape(url), rendered)

    def test_math_formatting_is_preserved(self):
        self.assertEqual(humanize_answer(r"x^2 + a_1"), "x² + a₁")
        self.assertEqual(humanize_answer("[Python](https://python.org/)"), "Python (https://python.org/)")


class SearchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        links.clear_cache()

    async def test_channels_are_verified_deduplicated_and_sorted(self):
        rows = [
            ("https://t.me/s/first_news/123", "News", "новости"),
            ("https://t.me/first_news", "News duplicate", "новости"),
            ("https://t.me/large_news", "News", "новости"),
            ("https://t.me/fake_news", "News", "новости"),
            ("https://irrelevant.example/", "wrong", "новости"),
        ]
        async def check(session, name):
            return {"first_news": ("Первый", 1000), "large_news": ("Большой", 9000)}.get(name)
        with patch.object(links, "_engine", AsyncMock(return_value=rows)) as engine, patch.object(links, "_catalog", AsyncMock(return_value=[])), patch.object(links, "_preview", AsyncMock(side_effect=check)) as checked:
            found = await links.find("дай канал с новостями")
            self.assertEqual([item.title for item in found], ["Большой", "Первый"])
            self.assertEqual(checked.await_count, 3)
            self.assertEqual(await links.find("дай канал с новостями"), found)
            self.assertEqual(engine.await_count, 1)

    async def test_irrelevant_and_dead_websites_are_dropped(self):
        rows = [("https://bad.example", "Porn", "unrelated"), ("https://python.org", "Python", "Official Python"), ("https://dead.example", "Python mirror", "Python")]
        async def get(session, url, timeout):
            return "<title>Welcome to Python.org</title>" if "python.org" in url else ""
        with patch.object(links, "_engine", AsyncMock(return_value=rows)), patch.object(links, "_get", AsyncMock(side_effect=get)) as fetched:
            found = await links.find("дай официальный сайт Python")
            self.assertEqual([item.url for item in found], ["https://python.org/"])
            self.assertEqual(fetched.await_count, 2)

    async def test_empty_and_underspecified_search(self):
        self.assertEqual(await links.answer("дай ссылку"), t("ru", "links.topic"))
        with patch.object(links, "find", AsyncMock(return_value=[])):
            self.assertEqual(await links.answer("дай канал про неизвестную тему"), t("ru", "links.empty"))

    async def test_catalog_search_uses_page_configuration(self):
        page = '"typesense_api_key":"public-search-fixture"'
        response = json.dumps({"hits": [{"document": {"link": "pythonbooks", "name": "Python Books", "tags": ["python"]}}, {"document": {"link": "joinchat"}}]})
        with patch.object(links, "_get", AsyncMock(side_effect=[page, response])) as get:
            rows = await links._catalog(None, "python")
            self.assertEqual(rows, [("https://t.me/pythonbooks", "Python Books", "python")])
            self.assertIn("/collections/channels/documents/search?", get.await_args_list[1].args[1])
            self.assertEqual(get.await_args_list[1].kwargs["headers"], {"X-Typesense-Api-Key": "public-search-fixture"})
            self.assertNotIn("X-Typesense-Api-Key", links._HEADERS)

    async def test_catalog_cards_do_not_borrow_neighbor_descriptions(self):
        page = (
            '<div class="channel-card"><h3 class="channel-card__title">AI</h3><a href="https://tlgrm.ru/channels/@aichannel">AI</a><div class="channel-card__description">AI news</div></div>'
            '<div class="channel-card"><h3 class="channel-card__title">Python</h3><a href="https://tlgrm.ru/channels/@pythonbooks">Python</a><div class="channel-card__description">Python books</div></div>'
        )
        with patch.object(links, "_get", AsyncMock(return_value=page)):
            rows = await links._catalog(None, "python")
            relevant = [row[0] for row in rows if links._relevant(row[1], row[2], row[0], "python")]
            self.assertEqual(relevant, ["https://t.me/pythonbooks"])

    async def test_search_budget(self):
        async def stalled(*args):
            await asyncio.sleep(10)
        with patch.object(links, "SEARCH_BUDGET", 0.01), patch.object(links, "_engine", stalled):
            self.assertEqual(await links.find("дай сайт python"), [])

    async def test_cancellation_is_not_swallowed(self):
        with patch.object(links, "_engine", AsyncMock(side_effect=asyncio.CancelledError)):
            with self.assertRaises(asyncio.CancelledError):
                await links.find("дай сайт python")

    async def test_private_dns_is_blocked(self):
        connector = links._PublicConnector()
        try:
            for address in ("127.0.0.1", "10.0.0.1", "::1", "169.254.169.254"):
                with patch.object(aiohttp.TCPConnector, "_resolve_host", AsyncMock(return_value=[{"host": address}])):
                    with self.assertRaises(OSError):
                        await connector._resolve_host("public.example", 443)
        finally:
            await connector.close()

    async def test_ai_routes_link_request_without_a_model_call(self):
        with patch.dict(os.environ, {}, clear=True):
            client = AIClient(Settings(bot_token="123456:TESTTOKEN", ai_provider="openai", ai_auto_fallback=False))
        with patch.object(links, "answer", AsyncMock(return_value="Проверенные ссылки")) as search, patch.object(client, "_call", AsyncMock()) as model:
            self.assertEqual(await client.reply([], "дай популярный канал с новостями"), "Проверенные ссылки")
            search.assert_awaited_once()
            model.assert_not_awaited()

    async def test_ordinary_reply_does_not_search(self):
        with patch.dict(os.environ, {}, clear=True):
            client = AIClient(Settings(bot_token="123456:TESTTOKEN", ai_provider="openai", ai_api_key="test", ai_model="test", ai_auto_fallback=False))
        with patch.object(links, "answer", AsyncMock()) as search, patch.object(client, "_call", AsyncMock(return_value=("Привет!", False))):
            self.assertEqual(await client.reply([], "привет"), "Привет!")
            search.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
