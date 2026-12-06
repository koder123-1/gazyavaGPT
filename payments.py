"""Пополнение внутреннего баланса за Telegram Stars (XTR)."""

from __future__ import annotations

import contextlib
import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    WebAppInfo,
)

from config import DEFAULT_TERMS, Settings
from billing import (
    IMAGE_COST_CENTS,
    INITIAL_BALANCE_CENTS,
    REQUEST_CREDIT_CENTS,
    TEXT_COST_CENTS,
    format_usd,
)
from i18n import normalize_lang, t
import models as model_catalog
from roles import ROLE_ADMIN, staff_ids
from runtime import Runtime, load_runtime
from store import Store

log = logging.getLogger("payments")
router = Router(name="payments")

PAYLOAD_PREFIX = "buy"
MODEL_PREFIX = "model"
MIN_STARS = 1
MAX_STARS = 10_000


class Purchase(StatesGroup):
    custom_stars = State()


# --------------------------------------------------------------------------- расчёты
def parse_payload(payload: str) -> tuple[int, int] | None:
    parts = (payload or "").split(":")
    if len(parts) != 3 or parts[0] != PAYLOAD_PREFIX:
        return None
    try:
        requests, stars = int(parts[1]), int(parts[2])
    except ValueError:
        return None
    if not (0 < requests <= 10_000_000 and 0 < stars <= 1_000_000):
        return None
    return requests, stars


def requests_for_stars(stars: int, runtime: Runtime) -> int:
    return max(1, stars * max(1, runtime.star_rate))


def parse_model_payload(payload: str) -> tuple[str, int] | None:
    """payload модели: model:<id>:<звёзд>."""
    parts = (payload or "").split(":")
    if len(parts) != 3 or parts[0] != MODEL_PREFIX:
        return None
    model_id, raw_stars = parts[1], parts[2]
    if not model_catalog.info(model_id):
        return None
    try:
        stars = int(raw_stars)
    except ValueError:
        return None
    if stars <= 0 or stars != model_catalog.stars(model_id):
        return None
    return model_id, stars


def is_valid_offer(runtime: Runtime, requests: int, stars: int) -> bool:
    """Набор из настроек или свободная сумма по действующему курсу."""
    if (requests, stars) in runtime.star_packages:
        return True
    return (
        MIN_STARS <= stars <= MAX_STARS
        and requests == requests_for_stars(stars, runtime)
    )


# --------------------------------------------------------------------------- тексты
def render_terms(settings: Settings, runtime: Runtime, lang: str = "ru") -> str:
    if settings.terms_text == DEFAULT_TERMS:
        return t(
            lang, "pay.terms", bot=escape(settings.bot_name),
            initial=format_usd(INITIAL_BALANCE_CENTS),
            rate=format_usd(runtime.star_rate * REQUEST_CREDIT_CENTS),
            text_cost=format_usd(TEXT_COST_CENTS), image_cost=format_usd(IMAGE_COST_CENTS),
        )
    return (
        settings.terms_text.replace("{bot}", escape(settings.bot_name))
        .replace("{rate}", format_usd(runtime.star_rate * REQUEST_CREDIT_CENTS))
        .replace("{text_cost}", format_usd(TEXT_COST_CENTS))
        .replace("{image_cost}", format_usd(IMAGE_COST_CENTS))
    )


def render_support(settings: Settings) -> str:
    contact = f" {escape(settings.support_contact)}" if settings.support_contact else ""
    return settings.support_text.replace("{contact}", contact)


def buy_kb(runtime: Runtime, settings: Settings, lang: str = "ru") -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{format_usd(requests * REQUEST_CREDIT_CENTS)} — {stars} ⭐",
                callback_data=f"pay:buy:{requests}:{stars}",
            )
        ]
        for requests, stars in runtime.star_packages
    ]
    # Поддержка автора токеном GRAM — только в мини-приложении, там адрес и комментарий.
    if settings.support_ready:
        try:
            from miniapp import webapp_url

            url = webapp_url(settings)
        except Exception:  # noqa: BLE001 — без webhook кнопку некуда вести
            url = ""
        if url:
            rows.insert(
                0,
                [
                    InlineKeyboardButton(
                        text=t(lang, "menu.donate"), web_app=WebAppInfo(url=url)
                    )
                ],
            )
    rows.append(
        [InlineKeyboardButton(text=t(lang, "pay.custom_button"), callback_data="pay:custom")]
    )
    rows.append(
        [
            InlineKeyboardButton(text=t(lang, "menu.terms"), callback_data="pay:terms"),
            InlineKeyboardButton(text=t(lang, "menu.support"), callback_data="pay:support"),
        ]
    )
    rows.append([InlineKeyboardButton(text=t(lang, "menu.home"), callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def render_buy(
    store: Store, settings: Settings, user_id: int
) -> tuple[str, InlineKeyboardMarkup]:
    runtime = await load_runtime(store, settings)
    lang = normalize_lang(await store.get_lang(user_id) or settings.default_lang)
    balance = await store.wallet_balance(user_id)
    packages = "\n".join(
        f"• <b>{format_usd(requests * REQUEST_CREDIT_CENTS)}</b> — <b>{stars}</b> ⭐"
        for requests, stars in runtime.star_packages
    )
    text = t(
        lang, "pay.menu", balance=format_usd(balance), packages=packages,
        rate=format_usd(runtime.star_rate * REQUEST_CREDIT_CENTS),
        minimum=MIN_STARS, maximum=MAX_STARS,
        text_cost=format_usd(TEXT_COST_CENTS), image_cost=format_usd(IMAGE_COST_CENTS),
    )
    return text, buy_kb(runtime, settings, lang)


async def send_stars_invoice(
    bot: Bot, chat_id: int, requests: int, stars: int, settings: Settings, lang: str = "ru"
) -> None:
    amount = format_usd(requests * REQUEST_CREDIT_CENTS)
    await bot.send_invoice(
        chat_id=chat_id,
        title=t(lang, "pay.invoice_title", amount=amount, bot=settings.bot_name)[:32],
        description=t(lang, "pay.invoice_desc", amount=amount, stars=stars),
        payload=f"{PAYLOAD_PREFIX}:{requests}:{stars}",
        currency="XTR",
        prices=[LabeledPrice(label=amount, amount=stars)],
        provider_token="",
    )


async def send_model_invoice(
    bot: Bot, chat_id: int, item: model_catalog.ModelInfo, settings: Settings, lang: str = "ru"
) -> None:
    await bot.send_invoice(
        chat_id=chat_id,
        title=f"{item.title} · {settings.bot_name}"[:32],
        description=t(
            lang, "pay.model_desc", model=item.title, stars=item.stars,
            cost=format_usd(TEXT_COST_CENTS),
        ),
        payload=f"{MODEL_PREFIX}:{item.id}:{item.stars}",
        currency="XTR",
        prices=[LabeledPrice(label=item.title, amount=item.stars)],
        provider_token="",
    )


# --------------------------------------------------------------------------- меню
@router.message(Command("buy"))
async def cmd_buy(message: Message, bot: Bot, store: Store, settings: Settings) -> None:
    user = message.from_user
    if user is None:
        return
    await store.ensure_user(user.id, user.username, user.first_name)

    if not settings.payments_enabled:
        lang = normalize_lang(await store.get_lang(user.id) or settings.default_lang)
        await message.reply(t(lang, "pay.disabled"))
        return

    text, kb = await render_buy(store, settings, user.id)
    if message.chat.type == "private":
        await message.answer(text, reply_markup=kb)
        return
    try:
        await bot.send_message(user.id, text, reply_markup=kb)
        await message.reply("💌 Меню пополнения отправил тебе в личку.")
    except TelegramAPIError:
        await message.reply("Напиши мне в личку /buy — там покажу тарифы 🙂")


@router.callback_query(F.data == "pay:menu")
async def cb_menu(call: CallbackQuery, bot: Bot, store: Store, settings: Settings) -> None:
    if call.from_user is None:
        return
    text, kb = await render_buy(store, settings, call.from_user.id)
    try:
        await bot.send_message(call.from_user.id, text, reply_markup=kb)
    except TelegramAPIError:
        await call.answer("Напиши боту в личку /buy", show_alert=True)
        return
    await call.answer("Отправил в личку 💌")


@router.callback_query(F.data == "pay:back")
async def cb_back(call: CallbackQuery, store: Store, settings: Settings) -> None:
    if call.from_user is None:
        return
    text, kb = await render_buy(store, settings, call.from_user.id)
    with contextlib.suppress(TelegramAPIError):
        await call.message.edit_text(text, reply_markup=kb)
    await call.answer()


@router.callback_query(F.data == "pay:terms")
async def cb_terms(call: CallbackQuery, store: Store, settings: Settings) -> None:
    runtime = await load_runtime(store, settings)
    lang = normalize_lang(await store.get_lang(call.from_user.id) or settings.default_lang)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn.back"), callback_data="pay:back")]]
    )
    with contextlib.suppress(TelegramAPIError):
        await call.message.edit_text(render_terms(settings, runtime, lang), reply_markup=kb)
    await call.answer()


@router.message(Command("terms"))
async def cmd_terms(message: Message, store: Store, settings: Settings) -> None:
    runtime = await load_runtime(store, settings)
    lang = (
        normalize_lang(await store.get_lang(message.from_user.id) or settings.default_lang)
        if message.from_user else normalize_lang(settings.default_lang)
    )
    await message.answer(render_terms(settings, runtime, lang))


# --------------------------------------------------------------------------- наборы
@router.callback_query(F.data.startswith("pay:buy:"))
async def cb_buy(call: CallbackQuery, bot: Bot, store: Store, settings: Settings) -> None:
    if call.from_user is None or call.data is None:
        return
    if not settings.payments_enabled:
        await call.answer("Пополнение сейчас отключено", show_alert=True)
        return

    parts = call.data.split(":")
    if len(parts) != 4:
        await call.answer("Неизвестный тариф", show_alert=True)
        return
    try:
        requests, stars = int(parts[2]), int(parts[3])
    except ValueError:
        await call.answer("Неизвестный тариф", show_alert=True)
        return

    runtime = await load_runtime(store, settings)
    if (requests, stars) not in runtime.star_packages:
        await call.answer("Тариф изменился — открой /buy заново", show_alert=True)
        return

    try:
        lang = normalize_lang(await store.get_lang(call.from_user.id) or settings.default_lang)
        await send_stars_invoice(bot, call.from_user.id, requests, stars, settings, lang)
    except TelegramAPIError as exc:
        log.warning("Не удалось выставить счёт %s: %s", call.from_user.id, exc)
        await call.answer("Не смог выставить счёт. Напиши мне в личку /buy", show_alert=True)
        return
    await call.answer()


# --------------------------------------------------------------------------- своя сумма
@router.callback_query(F.data == "pay:custom")
async def cb_custom(call: CallbackQuery, store: Store, settings: Settings, state: FSMContext) -> None:
    if call.from_user is None:
        return
    if not settings.payments_enabled:
        await call.answer("Пополнение сейчас отключено", show_alert=True)
        return
    if call.message.chat.type != "private":
        await call.answer("Свою сумму удобнее выбрать в личке: /buy", show_alert=True)
        return

    runtime = await load_runtime(store, settings)
    await state.set_state(Purchase.custom_stars)
    lang = normalize_lang(await store.get_lang(call.from_user.id) or settings.default_lang)
    await call.message.answer(t(
        lang, "pay.custom", minimum=MIN_STARS, maximum=MAX_STARS,
        rate=format_usd(runtime.star_rate * REQUEST_CREDIT_CENTS),
    ))
    await call.answer()


@router.message(Purchase.custom_stars, F.text)
async def on_custom_stars(
    message: Message, bot: Bot, store: Store, settings: Settings, state: FSMContext
) -> None:
    raw = (message.text or "").strip()
    if raw.startswith("/"):
        await state.clear()
        await message.answer("Отменено.")
        return
    if not raw.isdigit():
        await message.answer(
            f"Нужно целое число звёзд от {MIN_STARS} до {MAX_STARS}, например <code>40</code>."
        )
        return

    stars = int(raw)
    if not MIN_STARS <= stars <= MAX_STARS:
        await message.answer(
            f"Можно от {MIN_STARS} до {MAX_STARS} ⭐ за одну покупку."
        )
        return

    runtime = await load_runtime(store, settings)
    requests = requests_for_stars(stars, runtime)
    await state.clear()
    try:
        lang = normalize_lang(await store.get_lang(message.from_user.id) or settings.default_lang)
        await send_stars_invoice(bot, message.chat.id, requests, stars, settings, lang)
    except TelegramAPIError as exc:
        log.warning("Не удалось выставить счёт на %s звёзд: %s", stars, exc)
        await message.answer("Не смог выставить счёт. Попробуй ещё раз через /buy.")


@router.message(Purchase.custom_stars)
async def on_custom_non_text(message: Message) -> None:
    await message.answer("Пришли число звёзд, например <code>40</code>, или /cancel.")


# --------------------------------------------------------------------------- оплата
@router.pre_checkout_query()
async def on_pre_checkout(
    query: PreCheckoutQuery, store: Store, settings: Settings
) -> None:
    parsed = parse_payload(query.invoice_payload)
    model = parse_model_payload(query.invoice_payload)
    valid = False
    if model and query.currency == "XTR":
        _, stars = model
        valid = query.total_amount == stars
    elif parsed and query.currency == "XTR":
        runtime = await load_runtime(store, settings)
        requests, stars = parsed
        valid = is_valid_offer(runtime, requests, stars) and query.total_amount == stars
    await query.answer(
        ok=valid,
        error_message=None if valid else "Тариф изменился. Открой /buy и выбери пакет заново.",
    )


@router.message(F.successful_payment)
async def on_paid(message: Message, bot: Bot, store: Store, settings: Settings) -> None:
    user = message.from_user
    payment = message.successful_payment
    if user is None or payment is None:
        return
    lang = normalize_lang(await store.get_lang(user.id) or settings.default_lang)

    model = parse_model_payload(payment.invoice_payload)
    if not model:
        # Оплата модели, но каталог успел измениться: принимаем платёж,
        # записываем его для возврата и не оставляем пользователя без ответа.
        parts = (payment.invoice_payload or "").split(":")
        if len(parts) == 3 and parts[0] == MODEL_PREFIX:
            await store.ensure_user(user.id, user.username, user.first_name)
            await store.record_payment(
                user.id,
                0,
                payment.total_amount,
                payment.telegram_payment_charge_id,
                kind="model",
                model=parts[1] or None,
            )
            await message.answer(
                "Оплата получена, но тариф этой модели уже изменился. "
                "Напиши /paysupport — вернём звёзды."
            )
            await notify_admins(
                bot,
                f"⚠️ <b>Оплата устаревшей модели</b>\n"
                f"Пользователь: {escape(user.full_name)} (<code>{user.id}</code>)\n"
                f"Payload: <code>{escape(payment.invoice_payload)}</code>\n"
                f"Сумма: {payment.total_amount} ⭐ — нужен возврат.",
                store,
                settings,
            )
            return
    if model:
        model_id, _ = model
        await store.ensure_user(user.id, user.username, user.first_name)
        credited = await store.record_payment(
            user.id,
            0,
            payment.total_amount,
            payment.telegram_payment_charge_id,
            kind="model",
            model=model_id,
        )
        title = model_catalog.title(model_id)
        if credited:
            await store.grant_model(user.id, model_id)
            await store.set_model(user.id, model_id)
            log.info(
                "Оплата Stars: %s открыл модель %s за %s звёзд",
                user.id,
                model_id,
                payment.total_amount,
            )
            await message.answer(t(
                lang, "pay.model_paid", model=escape(title), cost=format_usd(TEXT_COST_CENTS)
            ))
            await notify_admins(
                bot,
                f"🧠 <b>Покупка модели</b>\n"
                f"Пользователь: {escape(user.full_name)} (<code>{user.id}</code>)\n"
                f"Модель: {escape(title)} за {payment.total_amount} ⭐",
                store,
                settings,
            )
        else:
            # Повтор старого successful_payment не должен вернуть доступ после
            # возврата Stars. Без новой записи платежа модель повторно не выдаём.
            await message.answer(t(lang, "pay.model_already"))
        return

    parsed = parse_payload(payment.invoice_payload)
    if not parsed:
        log.warning("Оплата с неизвестным payload: %r", payment.invoice_payload)
        await message.answer("Оплата прошла, но тариф не распознан. Напиши администратору через /paysupport.")
        return

    requests, _ = parsed
    stars = payment.total_amount
    await store.ensure_user(user.id, user.username, user.first_name)
    credited = await store.record_payment(
        user.id, requests, stars, payment.telegram_payment_charge_id
    )
    balance = format_usd(await store.wallet_balance(user.id))
    amount = format_usd(requests * REQUEST_CREDIT_CENTS)

    if credited:
        log.info("Оплата Stars: %s пополнил баланс на %s за %s звёзд", user.id, amount, stars)
        await message.answer(t(lang, "pay.paid", amount=amount, balance=balance))
        await notify_admins(
            bot,
            f"💰 <b>Покупка</b>\n"
            f"Пользователь: {escape(user.full_name)} (<code>{user.id}</code>)\n"
            f"Внутренний кредит: {amount} за {stars} ⭐",
            store,
            settings,
        )
    else:
        await message.answer(t(lang, "pay.already", balance=balance))


async def notify_admins(bot: Bot, text: str, store: Store, settings: Settings) -> None:
    for admin_id in await staff_ids(store, settings, min_role=ROLE_ADMIN):
        with contextlib.suppress(TelegramAPIError):
            await bot.send_message(admin_id, text)
