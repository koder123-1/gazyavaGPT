"""Рост аудитории: приглашения по ссылке и награды обеим сторонам.

Ссылка вида `https://t.me/bot?start=ref_<id>` обрабатывается в трёх местах:
обычный `/start`, гейт подписки (когда сообщение перехвачено) и кнопка
«Проверить подписку». Поэтому логика вынесена сюда, а не в handlers.py.
"""

from __future__ import annotations

import contextlib
import logging
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

import alerts
from config import Settings
from billing import REQUEST_CREDIT_CENTS, format_usd
from i18n import normalize_lang, t
from store import Store
import gamification

log = logging.getLogger("growth")

# Сколько времени после создания аккаунта приглашение ещё считается новым.
REF_WINDOW_SECONDS = 24 * 3600
PENDING_PREFIX = "pending_ref:"


def pending_key(user_id: int) -> str:
    return f"{PENDING_PREFIX}{user_id}"


async def remember_pending(store: Store, user_id: int, referrer_id: int) -> None:
    """Запоминает пригласителя, если гейт подписки не пустил к /start."""
    if referrer_id <= 0 or referrer_id == user_id:
        return
    if not await store.get_setting(pending_key(user_id)):
        await store.set_setting(pending_key(user_id), str(referrer_id))


async def parse_ref(payload: str) -> int:
    """`ref_12345` -> 12345, всё остальное -> 0."""
    value = (payload or "").strip()
    if not value.lower().startswith("ref_"):
        return 0
    raw = value[4:].strip()
    return int(raw) if raw.isascii() and raw.isdigit() and len(raw) <= 19 and 0 < int(raw) < 2**63 else 0


async def accept_referral(
    bot: Bot,
    store: Store,
    settings: Settings,
    invited_id: int,
    referrer_id: int,
    *,
    name: str | None = None,
) -> bool:
    """Фиксирует нового друга; выплата ждёт сетевую проверку в кабинетах."""
    if invited_id <= 0 or referrer_id <= 0 or invited_id == referrer_id:
        return False
    result = await store.queue_referral(
        referrer_id, invited_id, window_seconds=REF_WINDOW_SECONDS,
        reward_cents=settings.invite_reward * REQUEST_CREDIT_CENTS,
        invited_cents=settings.invited_reward * REQUEST_CREDIT_CENTS,
    )
    await store.delete_setting(pending_key(invited_id))
    if result["status"] not in {"pending", "review"}:
        return False
    awards = await store.settle_referrals(invited_id)
    await notify_referral_awards(bot, store, settings, awards)
    if any(row["invited_id"] == invited_id for row in awards):
        return True
    if result.get("created"):
        lang = normalize_lang(await store.get_lang(invited_id) or settings.default_lang)
        keyboard = None
        if settings.use_webhook:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text=t(lang, "app.button"), web_app=WebAppInfo(url=settings.base_url.rstrip("/") + "/app"))
            ]])
        with contextlib.suppress(TelegramAPIError):
            await bot.send_message(invited_id, t(lang, "invite.pending"), reply_markup=keyboard)
    return False


async def notify_referral_awards(bot: Bot, store: Store, settings: Settings, awards: list[dict]) -> None:
    for award in awards:
        try:
            await _notify_award(bot, store, settings, award)
        except Exception:  # noqa: BLE001 — деньги уже зачислены, уведомление не отменяет их
            log.warning("Referral credit notification failed")


async def _notify_award(bot: Bot, store: Store, settings: Settings, award: dict) -> None:
    referrer_id, invited_id = int(award["referrer_id"]), int(award["invited_id"])
    ref_lang = normalize_lang(await store.get_lang(referrer_id) or settings.default_lang)
    count = await store.referral_count(referrer_id)
    card = await store.user_card(invited_id) or {}
    display = escape(str(card.get("first_name") or f"id {invited_id}"))
    extra = ""
    try:
        events = await gamification.on_referral(
            store, referrer_id, ref_lang, invites=count
        )
        extra = gamification.format_events(events, ref_lang)
    except Exception:  # noqa: BLE001 — награда не должна ломать приглашение
        log.exception("Не удалось начислить XP за приглашение")
    try:
        invited_lang = normalize_lang(
            await store.get_lang(invited_id) or settings.default_lang
        )
        await gamification.on_referral_invited(store, invited_id, invited_lang)
    except Exception:  # noqa: BLE001
        log.exception("Не удалось начислить XP приглашённому")
    text = t(
        ref_lang,
        "invite.joined",
        name=display,
        amount=format_usd(int(award["reward_cents"])),
        count=count,
    )
    if extra:
        text += "\n\n" + extra
    with contextlib.suppress(TelegramAPIError):
        await bot.send_message(referrer_id, text)
    with contextlib.suppress(TelegramAPIError):
        await bot.send_message(invited_id, t(
            normalize_lang(await store.get_lang(invited_id) or settings.default_lang),
            "invite.welcome", amount=format_usd(int(award["invited_cents"])),
        ))
    log.info("Реферал: %s пригласил %s", referrer_id, invited_id)


async def notify_network_warning(bot: Bot, store: Store, settings: Settings, user_id: int, accounts: int) -> None:
    lang = normalize_lang(await store.get_lang(user_id) or settings.default_lang)
    with contextlib.suppress(TelegramAPIError):
        await bot.send_message(user_id, t(lang, "invite.network_warning", count=accounts))
    await alerts.notify(
        "referral", f"Общий IP в Mini App: {accounts} аккаунта за сутки.\n"
        f"Проверяемый пользователь: {user_id}.\n"
        "Совпадение сети не доказывает накрутку. Автобан не применялся.\n"
        "Начисления с совпадением отправлены на проверку: /referrals",
        key=f"referral-network:{user_id}",
    )


async def process_pending(
    bot: Bot, store: Store, settings: Settings, user
) -> bool:
    """Забирает отложенное приглашение для пользователя, если оно есть."""
    raw = await store.get_setting(pending_key(user.id))
    if not raw:
        return False
    try:
        referrer_id = int(str(raw).strip())
    except (TypeError, ValueError):
        await store.delete_setting(pending_key(user.id))
        return False
    name = user.first_name or (f"@{user.username}" if user.username else None)
    return await accept_referral(
        bot, store, settings, user.id, referrer_id, name=name
    )
