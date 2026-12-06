"""IP-сигналы рефералки: только авторизованный кабинет и доверенный ingress.

Telegram webhook не содержит IP участника. Адрес из HTTP нельзя брать из
initData/JSON или произвольного XFF. Один общий IP — повод для проверки
награды, а не доказательство накрутки и не основание автоматического бана.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
import time
from typing import Any

from aiohttp import web

from config import Settings

IP_HEADER = "CF-Connecting-IP"
PROBE_HEADER = "X-Referral-Network-Probe"
PROBE_WINDOW = 60
log = logging.getLogger("referral-guard")


def candidate_ip(request: web.Request) -> str | None:
    """Одиночный канонический адрес; доверие к его источнику задаётся отдельно."""
    values = request.headers.getall(IP_HEADER, []) if hasattr(request.headers, "getall") else [request.headers.get(IP_HEADER, "")]
    if len(values) != 1 or not values[0] or "%" in values[0]:
        return None
    try:
        address = ipaddress.ip_address(values[0].strip())
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        if not address.is_global or address.is_multicast or address.is_unspecified:
            return None
        return str(address)
    except ValueError:
        return None


def client_ip(request: web.Request, settings: Settings) -> str | None:
    # Это явное доверие заголовку единственного ingress, подтверждённое при
    # настройке хостинга. По умолчанию заголовкам доверия нет.
    if getattr(settings, "referral_ip_header", "").lower() != IP_HEADER.lower():
        return None
    return candidate_ip(request)


def fingerprint(address: str, secret: str) -> str:
    parsed = ipaddress.ip_address(address)
    if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped:
        parsed = parsed.ipv4_mapped
    return hmac.new(secret.encode(), b"gazyava:referral-ip:v1:" + parsed.packed, hashlib.sha256).hexdigest()


def probe_token(secret: str, stamp: int) -> str:
    message = f"gazyava:referral-proxy-probe:v1:{stamp}".encode()
    return f"{stamp}." + hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


async def probe(request: web.Request) -> web.Response:
    """Закрытая диагностика ingress: отпечаток вместо IP, без записи в БД."""
    settings: Settings = request.app["miniapp_settings"]
    token = request.headers.get(PROBE_HEADER, "")
    try:
        stamp = int(token.split(".", 1)[0])
    except (TypeError, ValueError):
        raise web.HTTPNotFound() from None
    if abs(time.time() - stamp) > PROBE_WINDOW or not hmac.compare_digest(token, probe_token(settings.bot_token, stamp)):
        raise web.HTTPNotFound()
    address = candidate_ip(request)
    return web.json_response({
        "candidate_header": IP_HEADER,
        "fingerprint": fingerprint(address, settings.bot_token) if address else None,
        "enabled": bool(client_ip(request, settings)),
        "reward_cents": settings.invite_reward,
    }, headers={"Cache-Control": "no-store"})


async def observe(request: web.Request, user_id: int) -> dict[str, Any]:
    """Вызывается только после проверки Telegram initData и гейта подписки."""
    settings: Settings = request.app["miniapp_settings"]
    store = request.app["miniapp_store"]
    address = client_ip(request, settings)
    if address is None:
        summary = await store.referral_guard_summary(user_id)
        return {**summary, "check_required": True, "reward_cents": settings.invite_reward}
    signal = await store.record_referral_network(user_id, fingerprint(address, settings.bot_token))
    from growth import notify_network_warning, notify_referral_awards

    # Сетевое уведомление не должно мешать сохранению счётчиков и начислению.
    awards = await store.settle_referrals(user_id)
    summary = await store.referral_guard_summary(user_id)
    bot = request.app["miniapp_bot"]
    await notify_referral_awards(bot, store, settings, awards)
    if signal.get("new_warning"):
        try:
            await notify_network_warning(bot, store, settings, user_id, int(signal["network_accounts"]))
        except Exception:  # noqa: BLE001 — предупреждение не отменяет сохранённую проверку
            log.warning("Referral network warning delivery failed")
    return {**summary, "reward_cents": settings.invite_reward}
