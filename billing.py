"""Внутренние USD-кредиты: все расчёты ведутся целыми центами."""

from __future__ import annotations

import re

INITIAL_BALANCE_CENTS = 5_000
TEXT_COST_CENTS = 1
IMAGE_COST_CENTS = 10
# Старые пакеты, награды и промокоды сохраняют покупательную способность.
REQUEST_CREDIT_CENTS = TEXT_COST_CENTS
IMAGE_CREDIT_CENTS = IMAGE_COST_CENTS
MAX_BALANCE_CENTS = 10**12


def format_usd(cents: int) -> str:
    if type(cents) is not int:
        raise ValueError("Сумма должна быть задана целыми центами")
    sign = "-" if cents < 0 else ""
    major, minor = divmod(abs(cents), 100)
    return f"{sign}${major}.{minor:02d}"


def parse_usd(raw: str) -> int:
    """Принимает 5, $5.25, 5,25; не округляет дробные центы."""
    if not isinstance(raw, str):
        raise ValueError("Введи сумму в долларах, например 5.25")
    value = raw.strip().replace(",", ".")
    match = re.fullmatch(r"([+-]?)\$?(\d{1,11})(?:\.(\d{1,2}))?", value)
    if not match:
        raise ValueError("Введи сумму в долларах с точностью до цента, например 5.25")
    amount = int(match[2]) * 100 + int((match[3] or "").ljust(2, "0") or "0")
    if amount > MAX_BALANCE_CENTS:
        raise ValueError("Слишком большая сумма")
    return -amount if match[1] == "-" else amount


def validate_cents(amount: int) -> int:
    if type(amount) is not int or abs(amount) > MAX_BALANCE_CENTS:
        raise ValueError("Некорректная сумма в центах")
    return amount


def wallet_payload(balance: int, spent: int, spent_today: int) -> dict[str, int]:
    return {
        "balance_cents": balance,
        "spent_cents": spent,
        "spent_today_cents": spent_today,
        "initial_cents": INITIAL_BALANCE_CENTS,
        "text_cost_cents": TEXT_COST_CENTS,
        "image_cost_cents": IMAGE_COST_CENTS,
    }
