"""Ручная проверка бонусов за приглашения, остановленных по сигналам сети."""

from __future__ import annotations

from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from billing import format_usd
from config import Settings
from growth import notify_referral_awards
from roles import ROLE_OWNER, has_admin_access, rank, resolve_role
from store import Store

router = Router(name="referral-review")

_REASONS = {
    "shared_ip": "Совпадение IP участников приглашения",
    "shared_network": "Несколько аккаунтов в одной сети",
    "shared_invited_ip": "Несколько аккаунтов в одной сети",
    "banned": "Участник заблокирован",
}


async def _show(message: Message, store: Store) -> None:
    rows = await store.referral_review_items(limit=10)
    if not rows:
        await message.answer("🛡 Реферальных начислений на проверке нет.")
        return
    await message.answer("🛡 <b>Реферальные начисления на проверке</b>\nОбщая сеть не доказывает накрутку. Проверь участников перед начислением.")
    for row in rows:
        invited_id = int(row["invited_id"])
        reason = _REASONS.get(str(row.get("reason") or ""), "Сетевой сигнал — нужна ручная проверка")
        await message.answer(
            f"Пригласил: <code>{int(row['referrer_id'])}</code>\n"
            f"Новый участник: <code>{invited_id}</code>\n"
            f"Награда: <b>{format_usd(int(row['reward_cents']))}</b>\n"
            f"Причина: {escape(reason)}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"refguard:approve:{invited_id}"),
                InlineKeyboardButton(text="❌ Отклонить", callback_data=f"refguard:reject:{invited_id}"),
            ]]),
        )


@router.message(Command("referrals"))
async def command(message: Message, settings: Settings, store: Store) -> None:
    if message.chat.type != "private" or message.from_user is None:
        return
    if not has_admin_access(await resolve_role(message.from_user.id, settings, store)):
        await message.answer("Проверка начислений доступна только администратору.")
        return
    await _show(message, store)


@router.callback_query(F.data.startswith("refguard:"))
async def review(call: CallbackQuery, bot: Bot, settings: Settings, store: Store) -> None:
    actor_id = call.from_user.id
    actor_role = await resolve_role(actor_id, settings, store)
    if not isinstance(call.message, Message) or call.message.chat.type != "private" or not has_admin_access(actor_role):
        await call.answer("Только администратор в личном чате.", show_alert=True)
        return
    if call.data == "refguard:menu":
        await call.answer()
        await _show(call.message, store)
        return
    parts = (call.data or "").split(":")
    if len(parts) != 3 or parts[1] not in {"approve", "reject"} or not parts[2].isdigit() or len(parts[2]) > 19:
        await call.answer("Кнопка устарела.")
        return
    invited_id = int(parts[2])
    if not 0 < invited_id < 2**63:
        await call.answer("Кнопка устарела.")
        return
    # Проверяем, что клик не позволяет сотруднику выдать деньги себе или
    # обойти старшинство, действующее для обычной выдачи средств в админке.
    items = await store.referral_review_items(limit=1000)
    item = next((row for row in items if int(row["invited_id"]) == invited_id), None)
    if item is None:
        await call.answer("Начисление уже проверено.", show_alert=True)
        return
    if actor_role != ROLE_OWNER:
        for uid in (int(item["referrer_id"]), invited_id):
            target_role = await resolve_role(uid, settings, store)
            if uid == actor_id or rank(target_role) >= rank(actor_role):
                await call.answer("Своё начисление и начисления старших проверяет владелец.", show_alert=True)
                return
    result = await store.review_referral(invited_id, parts[1] == "approve", reviewed_by=actor_id)
    status = result.get("status")
    if status == "credited":
        await notify_referral_awards(bot, store, settings, [result])
        text = "✅ Реферальная награда начислена."
    elif status == "rejected":
        text = "❌ Реферальная награда отклонена."
    elif status == "banned":
        text = "Участник заблокирован; начисление недоступно."
    else:
        text = "Начисление уже проверено."
    await call.answer(text, show_alert=True)
    if status in {"credited", "rejected"}:
        await call.message.edit_reply_markup(reply_markup=None)
