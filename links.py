"""Поиск ссылок по явной просьбе: сайты и публичные Telegram-каналы.

Адреса берём из поиска/каталога, затем проверяем HTTP-страницы. Модель не
сочиняет ссылки. Обычные вопросы не вызывают сетевой поиск.
"""

from __future__ import annotations

import asyncio
import base64
import html
import ipaddress
import json
import logging
import re
import time
import urllib.parse
from dataclasses import dataclass

import aiohttp

from i18n import normalize_lang, t

log = logging.getLogger("links")
SEARCH_TIMEOUT = 4.0
PREVIEW_TIMEOUT = 3.0
SEARCH_BUDGET = 9.0
CACHE_TTL = 900.0
PREVIEW_TTL = 3600.0
CACHE_LIMIT = 256
MAX_BODY = 768 * 1024
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; gazyavaGPT-LinkSearch/1.0)",
    "Accept-Language": "ru,en;q=0.8",
}

_RESOURCE = re.compile(
    r"\b(?:ссыл\w*|сыл\w*|линк\w*|посилан\w*|спасыл\w*|links?|url|"
    r"сайт\w*|вебсайт\w*|websites?|sites?|приложени\w*|додат\w*|apps?|сервис\w*|сервіс\w*|сэрвіс\w*|"
    r"канал\w*|channels?|тг|тэлеграм\w*|телеграм\w*|telegram)\b", re.I,
)
_CHANNEL = re.compile(r"\b(?:канал\w*|channels?|тг|тэлеграм\w*|телеграм\w*|telegram)\b", re.I)
_REQUEST = re.compile(
    r"\b(?:дай|дайте|скинь\w*|кинь\w*|пришли\w*|поделись|подкинь|"
    r"найди\w*|найти|ищи|ищу|нужен|нужны|нужна|поищи\w*|посоветуй\w*|порекомендуй\w*|подскажи\w*|покажи\w*|"
    r"знайди|знайдіть|порадь\w*|надішли\w*|дайте|знайдзі\w*|пара\w*|дашлі\w*|"
    r"give|send|share|find|recommend|suggest|show)\b", re.I,
)
_POPULAR = re.compile(r"\b(?:популяр\w*|лучш\w*|лепш\w*|найкращ\w*|топ\w*|хорош\w*|полезн\w*|best|popular|top)\b", re.I)
_WHERE = re.compile(
    r"\b(?:где|дзе|де|where|куда)\s+(?:скачать|спампаваць|завантажити|смотреть|"
    r"читать|купить|watch|read|buy|download)\b", re.I,
)
_HOWTO = re.compile(
    r"^(?:как|як|how\s+to)\s+(?:созда\w*|створ\w*|ствар\w*|настро\w*|"
    r"оформ\w*|продви\w*|раскрут\w*|create|make|build|set\s+up)\b", re.I,
)
_OTHER_TASK = re.compile(
    r"^(?:(?:переведи|проверь|исправь|почини|объясни|translate|explain)\b|"
    r"найди\s+ошибк|(?:дай|покажи|скинь)\s+(?:мне\s+)?(?:код|исходник|пример\s+кода)\b)", re.I,
)
_NOISE = re.compile(
    r"\b(?:пожалуйста|пожалуста|плиз|мне|нам|меня|дай|дайте|скинь\w*|кинь\w*|"
    r"пришли\w*|поделись|подкинь|найди\w*|найти|ищи|ищу|нужен|нужны|нужна|поищи\w*|посоветуй\w*|порекомендуй\w*|"
    r"подскажи\w*|покажи\w*|ссыл\w*|сыл\w*|линк\w*|посилан\w*|спасыл\w*|"
    r"телеграм\w*|тэлеграм\w*|telegram|тг|tg|канал\w*|channels?|"
    r"популяр\w*|лучш\w*|лепш\w*|найкращ\w*|топ\w*|хорош\w*|интересн\w*|полезн\w*|"
    r"сайт\w*|вебсайт\w*|websites?|sites?|сервис\w*|сервіс\w*|сэрвіс\w*|"
    r"знайди|знайдіть|порадь\w*|надішли\w*|знайдзі\w*|парай\w*|дашлі\w*|"
    r"калі|ласка|будь|на|про|об|о|по|с|со|для|з|із|пра|дзе|где|де|куда|"
    r"give|send|share|find|recommend|suggest|show|me|please|some|best|popular|top|"
    r"links?|url|a|an|the|to|about|for|with|of|where|can|i)\b", re.I,
)
_GENERIC = re.compile(
    r"^(?:официаль\w*|офіцій\w*|афіцый\w*|official|скача\w*|download\w*|"
    r"смотр\w*|чита\w*|куп\w*|завантаж\w*|спамп\w*|созда\w*|створ\w*|"
    r"create|watch|read|buy|бесплат\w*|free|несколько|разные|онлайн|online|и|and)$", re.I,
)

# Каталог даёт кандидатов, когда поисковик недоступен. Названия, существование
# и подписчики всё равно проверяются на t.me, список не зашит в код.
_CATEGORIES = (
    (r"новос|новин|навін|\bnews\b", "news", "новости новини навіны news"),
    (r"мем|юмор|смешн|гумар|гумор|\bmemes?\b|humou?r", "entertainment", "мемы юмор memes humor"),
    (r"программ|python|питон|технол|technology|coding", "tech", "технологии программирование technology coding"),
    (r"музык|музик|музык|\bmusic\b", "music", "музыка музика music"),
    (r"книг|\bbooks?\b", "books", "книги books"),
    (r"игр|ігр|гульн|\bgam", "gaming", "игры gaming"),
    (r"путеше|подорож|падарож|\btravel", "travel", "путешествия travel"),
    (r"англий|англій|англі|english|язык|мов", "language", "языки мовы language"),
    (r"образован|обучен|освіт|адукац|educat", "education", "образование обучение education"),
    (r"наук|\bscience", "education", "наука science"),
    (r"спорт|\bsport|fitness", "fitness", "спорт sport fitness"),
)


def wants_links(text: str) -> bool:
    value = (text or "").strip()[:400]
    if not value or _HOWTO.search(value) or _OTHER_TASK.search(value):
        return False
    return bool(
        (_RESOURCE.search(value) and (_REQUEST.search(value) or _POPULAR.search(value)))
        or _WHERE.search(value)
        or re.match(r"^(?:ссыл\w*|сыл\w*|посилання|спасылка|link)\s+(?:на|to)\b", value, re.I)
    )


def topic_of(text: str) -> str:
    value = _NOISE.sub(" ", (text or "")[:400])
    value = re.sub(r"[^\w\s.+-]", " ", value)
    return re.sub(r"\s+", " ", value).strip(" .-")[:120].strip()


def is_channel_query(text: str) -> bool:
    return bool(_CHANNEL.search(text or "")) and not re.search(r"youtube|ютуб", text, re.I)


def _keywords(topic: str) -> list[str]:
    words = re.findall(r"[\w]+", topic.lower().replace("ё", "е"))
    return [word for word in words if len(word) > 1 and not _GENERIC.fullmatch(word)][:12]


def _relevant(title: str, snippet: str, url: str, topic: str) -> bool:
    words = _keywords(topic)
    if not words:
        return False
    haystack = urllib.parse.unquote(title + " " + snippet + " " + url).lower().replace("ё", "е")
    # Все слова темы важны: «новости Минска» не должны стать любыми новостями.
    return all((word[:5] if re.search(r"[а-яіїєў]", word) and len(word) > 5 else word) in haystack for word in words)


@dataclass(frozen=True, slots=True)
class Link:
    url: str
    title: str
    snippet: str = ""
    subscribers: int = 0
    channel: bool = False


def _plain(fragment: str) -> str:
    value = re.sub(r"<[^>]+>", " ", fragment or "")
    value = html.unescape(value)
    value = re.sub(r"[\x00-\x1f\x7f]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def parse_ddg(body: str) -> list[tuple[str, str, str]]:
    rows = re.findall(
        r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*class=[\"']result-link[\"'][^>]*>"
        r"(.*?)</a>(.*?)(?=<a[^>]+[^>]*class=[\"']result-link|\Z)", body, re.S,
    )
    out = []
    for href, title, rest in rows[:12]:
        href = html.unescape(href)
        parsed = urllib.parse.urlsplit("https:" + href if href.startswith("//") else href)
        target = urllib.parse.parse_qs(parsed.query).get("uddg", [href])[0]
        snippet = re.search(r"class=[\"']result-snippet[\"'][^>]*>(.*?)</td>", rest, re.S)
        out.append((target, _plain(title), _plain(snippet.group(1)) if snippet else ""))
    return out


def parse_bing(body: str) -> list[tuple[str, str, str]]:
    out = []
    for block in re.findall(r'<li class="b_algo".*?</li>', body, re.S)[:12]:
        match = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not match:
            continue
        href = html.unescape(match.group(1))
        parsed = urllib.parse.urlsplit(href)
        if parsed.hostname in {"bing.com", "www.bing.com"}:
            token = urllib.parse.parse_qs(parsed.query).get("u", [""])[0]
            if not token.startswith("a1"):
                continue
            try:
                href = base64.urlsafe_b64decode(token[2:] + "=" * (-len(token[2:]) % 4)).decode("utf-8")
            except (ValueError, UnicodeError):
                continue
        snippet = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        out.append((href, _plain(match.group(2)), _plain(snippet.group(1)) if snippet else ""))
    return out


def _clean_url(url: str) -> str:
    try:
        parts = urllib.parse.urlsplit(html.unescape(url).strip())
        host = (parts.hostname or "").lower().rstrip(".")
        if parts.scheme not in {"http", "https"} or not host or parts.username or parts.password:
            return ""
        if parts.port not in {None, 80, 443} or "." not in host or host.endswith((".local", ".internal", ".localhost")):
            return ""
        try:
            if not ipaddress.ip_address(host).is_global:
                return ""
        except ValueError:
            pass
        if host == "localhost":
            return ""
        query = [(key, val) for key, val in urllib.parse.parse_qsl(parts.query)
                 if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid", "msockid"}]
        return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path or "/", urllib.parse.urlencode(query), ""))
    except (ValueError, UnicodeError):
        return ""


def channel_username(url: str) -> str:
    try:
        parts = urllib.parse.urlsplit(url if "://" in url else "https://" + url)
        if parts.hostname not in {"t.me", "www.t.me", "telegram.me"} or parts.username or parts.password:
            return ""
        path = parts.path.strip("/").split("/")
        if path and path[0] == "s":
            path = path[1:]
        name = path[0] if path else ""
        if name.lower() in {"joinchat", "share", "addstickers", "addemoji", "proxy", "socks", "login", "iv", "addtheme", "setlanguage", "c"}:
            return ""
        return name if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,31}", name) else ""
    except ValueError:
        return ""


class _PublicConnector(aiohttp.TCPConnector):
    async def _resolve_host(self, host, port, traces=None):
        addresses = await super()._resolve_host(host, port, traces)
        if any(not ipaddress.ip_address(row["host"]).is_global for row in addresses):
            raise OSError("Private addresses are not allowed for link search")
        return addresses


async def _get(session: aiohttp.ClientSession, url: str, timeout: float, *, headers: dict[str, str] | None = None) -> str:
    if not _clean_url(url):
        return ""
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout), max_redirects=3, headers=headers) as response:
            if response.status != 200 or not _clean_url(str(response.url)):
                return ""
            content_type = response.headers.get("Content-Type", "").lower()
            if content_type and not any(kind in content_type for kind in ("text/", "html", "xml", "application/json")):
                return ""
            data = bytearray()
            async for chunk in response.content.iter_chunked(32 * 1024):
                data.extend(chunk)
                if len(data) > MAX_BODY:
                    return ""
            return data.decode(response.charset or "utf-8", errors="replace")
    except (aiohttp.ClientError, OSError, asyncio.TimeoutError, UnicodeError, ValueError, LookupError):
        return ""


async def _engine(session: aiohttp.ClientSession, query: str, timeout: float) -> list[tuple[str, str, str]]:
    encoded = urllib.parse.quote_plus(query)
    ddg, bing = await asyncio.gather(
        _get(session, "https://lite.duckduckgo.com/lite/?q=" + encoded, timeout),
        _get(session, "https://www.bing.com/search?q=" + encoded, timeout),
    )
    return parse_ddg(ddg) + parse_bing(bing)


async def _catalog(session: aiohttp.ClientSession, topic: str) -> list[tuple[str, str, str]]:
    category = next(((slug, description) for pattern, slug, description in _CATEGORIES if re.search(pattern, topic, re.I)), None)
    slug, description = category or ("", "")
    body = await _get(session, "https://tlgrm.ru/channels" + ("/" + slug if slug else ""), SEARCH_TIMEOUT)
    out, seen = [], set()
    for block in re.split(r'<div class="channel-card">', body)[1:]:
        match = re.search(r'href="https://tlgrm\.ru/channels/@([A-Za-z0-9_]+)"', block)
        if not match:
            continue
        username = match.group(1)
        if username.lower() in seen:
            continue
        seen.add(username.lower())
        title = re.search(r'<h3 class="channel-card__title">(.*?)</h3>', block, re.S)
        context = re.search(r'<div class="channel-card__description">(.*?)</div>', block, re.S)
        out.append(("https://t.me/" + username, _plain(title.group(1)) if title else username,
                    description + " " + (_plain(context.group(1)) if context else "")))
    # Тот же публичный поиск, который вызывает форма каталога. Берём его
    # read-only токен со страницы на время запроса; в конфиг/логи он не попадает.
    token = re.search(r'"typesense_api_key"\s*:\s*"([^"\\]+)"', body)
    if token:
        params = urllib.parse.urlencode({
            "q": " ".join(_keywords(topic)), "query_by": "tokenized_name,tags,link",
            "query_by_weights": "120,30,10", "per_page": 12, "page": 1,
            "sort_by": "_eval(official:true):desc,subscribers:desc,_text_match:desc",
            "filter_by": "lang:[na,ru,uk,be,en]", "highlight_fields": "_",
        })
        data = await _get(session, "https://tlgrm.ru/_/collections/channels/documents/search?" + params,
                          SEARCH_TIMEOUT, headers={"X-Typesense-Api-Key": token.group(1)})
        try:
            hits = json.loads(data).get("hits", [])
        except (ValueError, AttributeError):
            hits = []
        if not isinstance(hits, list):
            hits = []
        for hit in hits[:12]:
            item = hit.get("document", {}) if isinstance(hit, dict) else {}
            username = channel_username("https://t.me/" + str(item.get("link", "")))
            if not username:
                continue
            title = _plain(str(item.get("name", username)))
            tags = item.get("tags") or []
            snippet = _plain(" ".join(str(tag) for tag in tags)) if isinstance(tags, list) else ""
            out.append(("https://t.me/" + username, title, snippet))
    return out


def parse_count(raw: str) -> int:
    value = html.unescape(raw).replace("\xa0", " ").replace("\u202f", " ").strip()
    match = re.fullmatch(r"([\d\s.,]+)\s*(млн|тыс\.?|mln|[KMBКМ])?", value, re.I)
    if not match:
        return 0
    unit = (match.group(2) or "").lower().rstrip(".")
    number = re.sub(r"\s", "", match.group(1))
    if not unit:
        number = number.replace(",", "").replace(".", "")
    else:
        number = number.replace(",", ".")
    try:
        multiplier = {"k": 1000, "к": 1000, "тыс": 1000, "m": 1000000, "м": 1000000, "млн": 1000000, "mln": 1000000, "b": 1000000000}.get(unit, 1)
        return max(0, int(float(number) * multiplier))
    except ValueError:
        return 0


def parse_preview(body: str) -> tuple[str, int] | None:
    # Контакт пользователя/бота тоже имеет title. Принимаем только канал с
    # явным счётчиком subscribers; members/contact/start bot не подходят.
    counter = re.search(r'<span class="counter_value">([^<]+)</span>\s*<span class="counter_type">subscribers</span>', body, re.S | re.I)
    fallback = re.search(r'class="tgme_page_extra"[^>]*>([^<]*\bsubscribers)\s*</div>', body, re.I)
    if not counter and not fallback:
        return None
    match = re.search(r'<meta[^>]*property="og:title"[^>]*content="([^"]+)"', body, re.S)
    if not match:
        return None
    title = _plain(match.group(1))[:150]
    count = parse_count(counter.group(1)) if counter else parse_count(re.sub(r"\s*subscribers.*", "", fallback.group(1), flags=re.I))
    return (title, count) if title and count > 0 else None


_CACHE: dict[str, tuple[float, list[Link]]] = {}
_PREVIEWS: dict[str, tuple[float, tuple[str, int] | None]] = {}


def _trim(cache: dict) -> None:
    if len(cache) > CACHE_LIMIT:
        cache.pop(min(cache, key=lambda key: cache[key][0]), None)


def clear_cache() -> None:
    _CACHE.clear()
    _PREVIEWS.clear()


async def _preview(session: aiohttp.ClientSession, username: str) -> tuple[str, int] | None:
    key = username.lower()
    cached = _PREVIEWS.get(key)
    if cached and time.monotonic() - cached[0] < (PREVIEW_TTL if cached[1] else 60):
        return cached[1]
    value = parse_preview(await _get(session, "https://t.me/s/" + username, PREVIEW_TIMEOUT))
    _PREVIEWS[key] = time.monotonic(), value
    _trim(_PREVIEWS)
    return value


async def _site(session: aiohttp.ClientSession, url: str, title: str, snippet: str, topic: str) -> Link | None:
    body = await _get(session, url, PREVIEW_TIMEOUT)
    if not body:
        return None
    page_title = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
    actual_title = _plain(page_title.group(1)) if page_title else title
    if re.search(r"captcha|just a moment|verify.*human|access denied|verification required", actual_title, re.I):
        return None
    if not _relevant(actual_title, snippet, url, topic):
        return None
    return Link(url, actual_title[:150] or title[:150], snippet[:240])


async def find(query: str, *, limit: int = 5, lang: str = "ru") -> list[Link]:
    topic = topic_of(query)
    limit = max(1, min(5, limit))
    if not _keywords(topic):
        return []
    channel_mode = is_channel_query(query)
    key = f"{normalize_lang(lang)}:{channel_mode}:{topic.lower()}:{limit}"
    cached = _CACHE.get(key)
    if cached and time.monotonic() - cached[0] < (CACHE_TTL if cached[1] else 30):
        return list(cached[1])

    async def search() -> list[Link]:
        connector = _PublicConnector(limit=16, limit_per_host=12)
        async with aiohttp.ClientSession(headers=_HEADERS, connector=connector) as session:
            search_query = "site:t.me " + topic if channel_mode else topic
            jobs = [_engine(session, search_query, SEARCH_TIMEOUT)]
            if channel_mode:
                jobs.append(asyncio.wait_for(_catalog(session, topic), timeout=SEARCH_TIMEOUT))
            batches = await asyncio.gather(*jobs, return_exceptions=True)
            for batch in batches:
                if isinstance(batch, asyncio.CancelledError):
                    raise batch
            candidates, seen = [], set()
            for url, title, snippet in [row for batch in batches if isinstance(batch, list) for row in batch]:
                clean = _clean_url(url)
                if not clean or not _relevant(title, snippet, clean, topic):
                    continue
                host = urllib.parse.urlsplit(clean).hostname
                if host and any(host == name or host.endswith("." + name) for name in ("bing.com", "duckduckgo.com", "google.com")):
                    continue
                username = channel_username(clean)
                if channel_mode and not username:
                    continue
                if not channel_mode and urllib.parse.urlsplit(clean).hostname in {"t.me", "telegram.me"}:
                    continue
                dedup = username.lower() if channel_mode else urllib.parse.urlsplit(clean).netloc.lower()
                if dedup in seen:
                    continue
                seen.add(dedup)
                candidates.append((clean, title, snippet, username))
                if len(candidates) >= 12:
                    break

            if channel_mode:
                checks = await asyncio.gather(*(_preview(session, row[3]) for row in candidates), return_exceptions=True)
                found = [Link("https://t.me/" + row[3], check[0], row[2][:240], check[1], True)
                         for row, check in zip(candidates, checks) if isinstance(check, tuple)]
                found.sort(key=lambda item: item.subscribers, reverse=True)
            else:
                checks = await asyncio.gather(*(_site(session, url, title, snippet, topic)
                                                for url, title, snippet, _ in candidates[:6]), return_exceptions=True)
                found = [item for item in checks if isinstance(item, Link)]
            return found[:limit]

    try:
        result = await asyncio.wait_for(search(), timeout=SEARCH_BUDGET)
    except (asyncio.TimeoutError, aiohttp.ClientError, OSError, ValueError):
        result = []
    _CACHE[key] = time.monotonic(), result
    _trim(_CACHE)
    # Текст запроса не попадает в логи.
    log.info("Поиск ссылок: channels=%s results=%s", channel_mode, len(result))
    return list(result)


def human_count(value: int, lang: str = "ru") -> str:
    unit = ""
    for threshold, suffix in ((1000000000, "B"), (1000000, "M"), (1000, "K")):
        if value >= threshold:
            value, unit = value / threshold, suffix
            break
    number = f"{value:.1f}".rstrip("0").rstrip(".") if unit else str(value)
    if normalize_lang(lang) == "en":
        return number + unit
    suffixes = {"ru": {"K": "тыс.", "M": "млн", "B": "млрд"}, "uk": {"K": "тис.", "M": "млн", "B": "млрд"}, "be": {"K": "тыс.", "M": "млн", "B": "млрд"}}
    return number.replace(".", ",") + (" " + suffixes[normalize_lang(lang)][unit] if unit else "")


def render_block(results: list[Link], lang: str = "ru", *, limit: int = 5) -> str:
    if not results:
        return t(lang, "links.empty")
    rows = [t(lang, "links.channels" if all(item.channel for item in results) else "links.sites")]
    for index, item in enumerate(results[:limit], 1):
        meta = " — " + t(lang, "links.subs", count=human_count(item.subscribers, lang)) if item.subscribers else ""
        rows.append(f"{index}) {item.title}{meta}\n{item.url}")
    return "\n\n".join(rows)


async def answer(query: str, *, lang: str = "ru") -> str:
    if not _keywords(topic_of(query)):
        return t(lang, "links.topic")
    return render_block(await find(query, lang=lang), lang)
