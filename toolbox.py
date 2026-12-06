"""Быстрые команды-инструменты: считалка, генераторы, конвертеры и ИИ-команды.

Здесь собрано то, что не требует ИИ (калькулятор, пароль, UUID, хеши, Base64,
единицы, даты, цвет, QR, системы счисления, URL, счётчик, кубик) и несколько
учебных команд поверх общего ответчика (`/translate`, `/summary`, `/explain`,
`/quiz`). Утилиты без ИИ не списывают баланс.
"""

from __future__ import annotations

import ast
import base64
import binascii
import contextlib
import hashlib
import io
import json
import math
import operator
import random
import re
import secrets
import string
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from ai import AIClient
from billing import IMAGE_COST_CENTS, TEXT_COST_CENTS, format_usd
from config import Settings
from i18n import normalize_lang, t
from store import Store

router = Router(name="toolbox")

# Команды, которые имеют смысл только в личке.
PRIVATE_ONLY = {"todo", "stats", "password"}

TODO_LIMIT = 20
TODO_ITEM_CHARS = 200


# --------------------------------------------------------------------------- helpers
async def _lang(store: Store, settings: Settings, user_id: int) -> str:
    return normalize_lang(await store.get_lang(user_id) or settings.default_lang)


def _arg(message: Message) -> str:
    """Текст после команды."""
    parts = (message.text or "").split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def _reply_text(message: Message) -> str:
    replied = message.reply_to_message
    if replied is None:
        return ""
    return (replied.text or replied.caption or "").strip()


def _payload(message: Message) -> str:
    """Аргумент команды, а если его нет — текст сообщения, на которое ответили."""
    return _arg(message) or _reply_text(message)


async def _private_or_hint(message: Message, lang: str, settings: Settings) -> bool:
    """True, если можно продолжать. В группе подсказывает написать в личку."""
    if message.chat.type == "private":
        return True
    me = await message.bot.me()
    await message.reply(
        t(lang, "tool.private", username=me.username or settings.bot_name)
    )
    return False


async def _need_text(message: Message, lang: str) -> None:
    await message.reply(t(lang, "tool.need_text"))


# --------------------------------------------------------------------------- калькулятор
_ALLOWED_NODES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.USub,
    ast.UAdd,
    ast.Call,
    ast.Name,
    ast.Load,
)

_FUNCS = {
    "abs": abs,
    "round": round,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "log": math.log,
    "log2": math.log2,
    "log10": math.log10,
    "exp": math.exp,
    "floor": math.floor,
    "ceil": math.ceil,
    "factorial": math.factorial,
    "gcd": math.gcd,
    "degrees": math.degrees,
    "radians": math.radians,
}

_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


class _CalcError(Exception):
    pass


def _eval_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise _CalcError
        return node.value
    if isinstance(node, ast.UnaryOp):
        value = _eval_node(node.operand)
        return -value if isinstance(node.op, ast.USub) else +value
    if isinstance(node, ast.BinOp):
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow):
            # Не даём посчитать 9**9**9 и подвесить бота.
            if abs(right) > 1000 or abs(left) > 1e6:
                raise _CalcError
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise _CalcError
        functions = {
            ast.Add: operator.add,
            ast.Sub: operator.sub,
            ast.Mult: operator.mul,
            ast.Div: operator.truediv,
            ast.FloorDiv: operator.floordiv,
            ast.Mod: operator.mod,
            ast.Pow: operator.pow,
        }
        return functions[type(node.op)](left, right)
    if isinstance(node, ast.Name):
        if node.id in _CONSTS:
            return _CONSTS[node.id]
        raise _CalcError
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCS:
            raise _CalcError
        if node.keywords:
            raise _CalcError
        args = [_eval_node(arg) for arg in node.args]
        if node.func.id == "factorial" and args and abs(args[0]) > 170:
            raise _CalcError
        return _FUNCS[node.func.id](*args)
    raise _CalcError


def calculate(expression: str) -> str:
    """Безопасно считает арифметику. Бросает _CalcError на мусоре."""
    source = (
        expression.replace("×", "*")
        .replace("÷", "/")
        .replace("−", "-")
        .replace("^", "**")
        .strip()
    )
    # Десятичная запятая (3,5), но не разделитель аргументов в gcd(12, 18).
    source = re.sub(r"(?<=\d),(?=\d)", ".", source)
    if not source or len(source) > 300:
        raise _CalcError
    tree = ast.parse(source, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise _CalcError
    value = _eval_node(tree)
    if isinstance(value, complex):
        raise _CalcError
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise _CalcError
        if value.is_integer() and abs(value) < 1e15:
            value = int(value)
        else:
            text = f"{value:.10g}"
            return text
    if isinstance(value, int) and abs(value) > 10**18:
        raise _CalcError
    return str(value)


@router.message(Command("calc", "math", "кальк", "посчитай"))
async def cmd_calc(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    expression = _payload(message)
    if not expression:
        await message.reply(t(lang, "calc.help"))
        return
    try:
        result = calculate(expression)
    except (SyntaxError, _CalcError, ValueError, OverflowError, TypeError):
        await message.reply(t(lang, "calc.error"))
        return
    await message.reply(
        t(lang, "calc.result", expr=escape(expression[:120]), result=escape(result)),
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- генераторы
@router.message(Command("random", "рандом", "случайное"))
async def cmd_random(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    raw = _arg(message)
    if "|" in raw:
        choices = [item.strip() for item in raw.split("|") if item.strip()]
        if len(choices) < 2:
            await message.reply(t(lang, "random.help"))
            return
        value = random.choice(choices)
        await message.reply(t(lang, "random.choice", value=escape(value)), parse_mode="HTML")
        return
    numbers = [part for part in raw.replace(",", " ").split() if part]
    try:
        if not numbers:
            low, high = 1, 100
        elif len(numbers) == 1:
            low, high = 1, int(numbers[0])
        else:
            low, high = int(numbers[0]), int(numbers[1])
    except ValueError:
        await message.reply(t(lang, "random.help"))
        return
    if low > high:
        low, high = high, low
    if high - low > 10**9:
        await message.reply(t(lang, "random.help"))
        return
    await message.reply(
        t(lang, "random.number", value=random.randint(low, high), low=low, high=high),
        parse_mode="HTML",
    )


@router.message(Command("coin", "монетка", "орёл"))
async def cmd_coin(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    side = random.choice(("heads", "tails"))
    await message.reply(
        t(lang, "coin.result", value=t(lang, f"coin.{side}")), parse_mode="HTML"
    )


@router.message(Command("dice", "кубик", "кости"))
async def cmd_dice(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    raw = _arg(message)
    try:
        sides = int(raw) if raw else 6
    except ValueError:
        sides = 6
    if not 2 <= sides <= 100:
        sides = 6
    await message.reply(
        t(lang, "dice.result", value=random.randint(1, sides), sides=sides),
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- кодирование
@router.message(Command("password", "пароль"))
async def cmd_password(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else normalize_lang(settings.default_lang)
    if not await _private_or_hint(message, lang, settings) or user is None:
        return
    raw = _arg(message)
    try:
        length = int(raw) if raw else 16
    except ValueError:
        length = 16
    length = max(8, min(length, 64))
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
    while True:
        value = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c.islower() for c in value)
            and any(c.isupper() for c in value)
            and any(c.isdigit() for c in value)
            and any(c in "!@#$%^&*()-_=+" for c in value)
        ):
            break
    await message.reply(
        t(lang, "password.result", length=length, value=escape(value)),
        parse_mode="HTML",
    )


@router.message(Command("uuid"))
async def cmd_uuid(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    raw = _arg(message)
    try:
        count = int(raw) if raw else 1
    except ValueError:
        count = 1
    count = max(1, min(count, 10))
    values = [str(uuid.uuid4()) for _ in range(count)]
    await message.reply(
        t(lang, "uuid.result", count=count, value="\n".join(values)),
        parse_mode="HTML",
    )


_HASH_ALGORITHMS = {
    "md5": (hashlib.md5, "MD5"),
    "sha1": (hashlib.sha1, "SHA-1"),
    "sha256": (hashlib.sha256, "SHA-256"),
    "sha512": (hashlib.sha512, "SHA-512"),
}


def digest_text(text: str, algorithm: str = "sha256") -> tuple[str, str]:
    item = _HASH_ALGORITHMS.get(algorithm.lower())
    if item is None:
        raise _ToolError("unknown_algorithm")
    function, label = item
    return label, function(text.encode("utf-8")).hexdigest()


@router.message(Command("hash", "хеш"))
async def cmd_hash(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    raw = _payload(message)
    if not raw:
        await _need_text(message, lang)
        return
    algorithm = "sha256"
    first, _, rest = raw.partition(" ")
    if first.lower() in _HASH_ALGORITHMS and rest.strip():
        algorithm = first.lower()
        raw = rest.strip()
    elif first.lower() in _HASH_ALGORITHMS and not rest.strip():
        await _need_text(message, lang)
        return
    label, digest = digest_text(raw, algorithm)
    await message.reply(
        t(lang, "hash.result", algo=label, value=digest), parse_mode="HTML"
    )


@router.message(Command("base64", "б64"))
async def cmd_base64(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    raw = _payload(message)
    if not raw:
        await _need_text(message, lang)
        return
    mode, _, rest = raw.partition(" ")
    if mode.lower() in {"decode", "декод", "расшифруй"} and rest.strip():
        try:
            decoded = base64.b64decode(rest.strip(), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            await message.reply(t(lang, "b64.error"))
            return
        await message.reply(
            t(lang, "b64.decoded", value=escape(decoded[:1500])), parse_mode="HTML"
        )
        return
    if mode.lower() in {"encode", "код", "зашифруй"} and rest.strip():
        raw = rest.strip()
    encoded = base64.b64encode(raw.encode("utf-8")).decode("ascii")
    await message.reply(
        t(lang, "b64.encoded", value=encoded[:1500]), parse_mode="HTML"
    )


@router.message(Command("count", "счёт", "счет"))
async def cmd_count(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    text = _payload(message)
    if not text:
        await _need_text(message, lang)
        return
    await message.reply(
        t(
            lang,
            "count.result",
            chars=len(text),
            nospace=len("".join(text.split())),
            words=len(text.split()),
            lines=len(text.splitlines()) or 1,
        ),
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- конвертер единиц
class _ToolError(ValueError):
    """Понятная ошибка разбора аргументов утилиты."""


# Базовая единица для каждой группы и коэффициент пересчёта к ней.
_UNIT_GROUPS: dict[str, dict[str, tuple[float, str]]] = {
    "length": {
        "mm": (0.001, "mm"),
        "cm": (0.01, "cm"),
        "m": (1.0, "m"),
        "km": (1000.0, "km"),
        "in": (0.0254, "in"),
        "ft": (0.3048, "ft"),
        "yd": (0.9144, "yd"),
        "mi": (1609.344, "mi"),
        "nmi": (1852.0, "nmi"),
    },
    "mass": {
        "mg": (0.001, "mg"),
        "g": (1.0, "g"),
        "kg": (1000.0, "kg"),
        "t": (1_000_000.0, "t"),
        "oz": (28.349523125, "oz"),
        "lb": (453.59237, "lb"),
    },
    "volume": {
        "ml": (0.001, "ml"),
        "l": (1.0, "l"),
        "m3": (1000.0, "m³"),
        "cm3": (0.001, "cm³"),
        "gal": (3.785411784, "gal"),
        "pt": (0.473176473, "pt"),
    },
    "temperature": {
        "c": (1.0, "°C"),
        "f": (1.0, "°F"),
        "k": (1.0, "K"),
    },
    "speed": {
        "m/s": (1.0, "m/s"),
        "km/h": (0.2777777778, "km/h"),
        "mph": (0.44704, "mph"),
        "kn": (0.5144444444, "kn"),
    },
    "data": {
        "b": (1.0, "B"),
        "kb": (1_000.0, "KB"),
        "mb": (1_000_000.0, "MB"),
        "gb": (1_000_000_000.0, "GB"),
        "tb": (1_000_000_000_000.0, "TB"),
        "kib": (1024.0, "KiB"),
        "mib": (1024.0**2, "MiB"),
        "gib": (1024.0**3, "GiB"),
        "tib": (1024.0**4, "TiB"),
    },
    "time": {
        "ms": (0.001, "ms"),
        "s": (1.0, "s"),
        "min": (60.0, "min"),
        "h": (3600.0, "h"),
        "day": (86400.0, "day"),
        "week": (604800.0, "week"),
    },
    "area": {
        "cm2": (0.0001, "cm²"),
        "m2": (1.0, "m²"),
        "km2": (1_000_000.0, "km²"),
        "ha": (10000.0, "ha"),
        "acre": (4046.8564224, "acre"),
        "ft2": (0.09290304, "ft²"),
    },
}

_UNIT_ALIASES = {
    "millimeter": "mm", "millimeters": "mm", "миллиметр": "mm", "миллиметры": "mm", "мм": "mm",
    "centimeter": "cm", "centimeters": "cm", "сантиметр": "cm", "сантиметры": "cm", "см": "cm",
    "meter": "m", "meters": "m", "метр": "m", "метры": "m", "м": "m",
    "kilometer": "km", "kilometers": "km", "километр": "km", "километры": "km", "км": "km",
    "inch": "in", "inches": "in", "дюйм": "in", "дюймы": "in",
    "foot": "ft", "feet": "ft", "фут": "ft", "футы": "ft",
    "yard": "yd", "yards": "yd", "ярд": "yd", "ярды": "yd",
    "mile": "mi", "miles": "mi", "миля": "mi", "мили": "mi", "миль": "mi",
    "nauticalmile": "nmi", "nauticalmiles": "nmi", "морскаямиля": "nmi",
    "milligram": "mg", "milligrams": "mg", "миллиграмм": "mg", "мг": "mg",
    "gram": "g", "grams": "g", "грамм": "g", "граммы": "g", "г": "g",
    "kilogram": "kg", "kilograms": "kg", "килограмм": "kg", "килограммы": "kg", "кг": "kg",
    "ton": "t", "tons": "t", "tonne": "t", "tonnes": "t", "тонна": "t", "тонны": "t", "т": "t",
    "ounce": "oz", "ounces": "oz", "унция": "oz", "унции": "oz",
    "pound": "lb", "pounds": "lb", "фунт": "lb", "фунты": "lb",
    "milliliter": "ml", "milliliters": "ml", "миллилитр": "ml", "миллилитры": "ml", "мл": "ml",
    "liter": "l", "liters": "l", "litre": "l", "litres": "l",
    "литр": "l", "литры": "l", "л": "l",
    "m³": "m3", "м3": "m3", "кубометр": "m3", "кубометры": "m3",
    "см3": "cm3", "gallon": "gal", "gallons": "gal", "галлон": "gal", "галлоны": "gal",
    "pint": "pt", "pints": "pt", "пинта": "pt", "пинты": "pt",
    "celsius": "c", "цельсий": "c", "fahrenheit": "f", "фаренгейт": "f",
    "kelvin": "k", "кельвин": "k",
    "kilometerhour": "km/h", "kmh": "km/h", "км/ч": "km/h", "кмч": "km/h",
    "mileshour": "mph", "миль/ч": "mph",
    "knot": "kn", "knots": "kn", "узел": "kn", "узлы": "kn",
    "byte": "b", "bytes": "b", "байт": "b", "байты": "b", "байтов": "b",
    "kilobyte": "kb", "kilobytes": "kb", "килобайт": "kb", "кб": "kb",
    "megabyte": "mb", "megabytes": "mb", "мегабайт": "mb", "мб": "mb",
    "gigabyte": "gb", "gigabytes": "gb", "гигабайт": "gb", "гб": "gb",
    "terabyte": "tb", "terabytes": "tb", "терабайт": "tb", "тб": "tb",
    "kibibyte": "kib", "кибибайт": "kib",
    "mebibyte": "mib", "мебибайт": "mib",
    "gibibyte": "gib", "гибибайт": "gib",
    "tebibyte": "tib", "тебибайт": "tib",
    "millisecond": "ms", "milliseconds": "ms", "миллисекунда": "ms", "мс": "ms",
    "second": "s", "seconds": "s", "sec": "s", "secs": "s", "секунда": "s",
    "секунды": "s", "сек": "s", "с": "s",
    "minute": "min", "minutes": "min", "минута": "min", "минуты": "min", "мин": "min",
    "hour": "h", "hours": "h", "hr": "h", "hrs": "h", "час": "h", "часы": "h", "ч": "h",
    "day": "day", "days": "day", "день": "day", "дня": "day", "дней": "day", "д": "day",
    "week": "week", "weeks": "week", "неделя": "week", "недели": "week", "нед": "week",
    "cm²": "cm2", "см2": "cm2", "m²": "m2", "м2": "m2",
    "km²": "km2", "км2": "km2", "hectare": "ha", "hectares": "ha", "гектар": "ha",
    "acres": "acre", "акр": "acre", "акры": "acre", "ft²": "ft2", "фут2": "ft2",
}


def _normalize_unit(raw: str) -> str:
    value = raw.strip().lower().replace("°", "").replace("²", "2").replace("³", "3")
    value = value.replace(" ", "")
    return _UNIT_ALIASES.get(value, value)


def _find_unit(raw: str) -> tuple[str, str, float, str] | None:
    key = _normalize_unit(raw)
    for group, units in _UNIT_GROUPS.items():
        if key in units:
            factor, label = units[key]
            return group, key, factor, label
    return None


def _to_kelvin(value: float, unit: str) -> float:
    if unit == "c":
        return value + 273.15
    if unit == "f":
        return (value - 32.0) * 5.0 / 9.0 + 273.15
    return value


def _from_kelvin(value: float, unit: str) -> float:
    if unit == "c":
        return value - 273.15
    if unit == "f":
        return (value - 273.15) * 9.0 / 5.0 + 32.0
    return value


def convert_units(value: float, source: str, target: str) -> tuple[float, str, str]:
    """Переводит значение между единицами. Возвращает (значение, источник, цель)."""
    src = _find_unit(source)
    dst = _find_unit(target)
    if src is None or dst is None:
        raise _ToolError("unknown_unit")
    if src[0] != dst[0]:
        raise _ToolError("different_groups")
    if src[0] == "temperature":
        result = _from_kelvin(_to_kelvin(value, src[1]), dst[1])
    else:
        result = value * src[2] / dst[2]
    if not math.isfinite(result):
        raise _ToolError("overflow")
    return result, src[3], dst[3]


def format_measure(value: float) -> str:
    if value == 0:
        return "0"
    if abs(value) >= 1_000_000_000 or abs(value) < 0.000001:
        return f"{value:.8g}"
    text = f"{value:.8f}".rstrip("0").rstrip(".")
    return text if text != "-0" else "0"


def parse_convert_args(raw: str) -> tuple[float, str, str] | None:
    parts = re.sub(r"\s+(?:в|to|->|=>|→)\s+", " ", raw.strip(), flags=re.I).split()
    if len(parts) != 3:
        return None
    try:
        value = float(parts[0].replace(",", "."))
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value, parts[1], parts[2]


@router.message(Command("convert", "unit", "конверт", "единицы"))
async def cmd_convert(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    parsed = parse_convert_args(_payload(message))
    if parsed is None:
        await message.reply(t(lang, "tool.convert.help"), parse_mode="HTML")
        return
    value, source, target = parsed
    try:
        result, source_label, target_label = convert_units(value, source, target)
    except _ToolError:
        await message.reply(t(lang, "tool.convert.bad"), parse_mode="HTML")
        return
    await message.reply(
        t(
            lang,
            "tool.convert.result",
            value=escape(format_measure(value)),
            source=escape(source_label),
            result=escape(format_measure(result)),
            target=escape(target_label),
        ),
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- дата и таймстемпы
def parse_moment(raw: str) -> datetime:
    """Разбирает Unix-время, ISO-дату или ДД.ММ.ГГГГ и возвращает время UTC."""
    value = (raw or "").strip()
    if not value:
        return datetime.now(timezone.utc)
    digits = value.replace("+", "").replace("-", "")
    if digits.isdigit() and 9 <= len(digits) <= 13:
        number = int(value)
        if len(digits) >= 12:
            number = number / 1000
        try:
            return datetime.fromtimestamp(number, timezone.utc)
        except (ValueError, OverflowError, OSError) as exc:
            raise _ToolError("bad_date") from exc

    european = re.fullmatch(
        r"(\d{1,2})[./](\d{1,2})[./](\d{2,4})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?",
        value,
    )
    if european:
        day, month, year, hour, minute, second = european.groups()
        year_number = int(year)
        if year_number < 100:
            year_number += 2000
        try:
            return datetime(
                year_number,
                int(month),
                int(day),
                int(hour or 0),
                int(minute or 0),
                int(second or 0),
                tzinfo=timezone.utc,
            )
        except ValueError as exc:
            raise _ToolError("bad_date") from exc

    normalized = value.replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise _ToolError("bad_date") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def format_moment(moment: datetime) -> tuple[str, str, str, str]:
    utc = moment.astimezone(timezone.utc)
    local = utc.astimezone(timezone(timedelta(hours=3)))
    return (
        utc.strftime("%d.%m.%Y %H:%M:%S"),
        local.strftime("%d.%m.%Y %H:%M:%S"),
        str(int(utc.timestamp())),
        utc.isoformat(timespec="seconds").replace("+00:00", "Z"),
    )


@router.message(Command("date", "timestamp", "дата", "таймштамп"))
async def cmd_date(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    raw = _payload(message)
    try:
        moment = parse_moment(raw)
    except _ToolError:
        await message.reply(t(lang, "tool.date.bad"), parse_mode="HTML")
        return
    utc, local, timestamp, iso = format_moment(moment)
    await message.reply(
        t(
            lang,
            "tool.date.result",
            utc=utc,
            local=local,
            zone=escape(t(lang, "date.zone")),
            timestamp=timestamp,
            iso=escape(iso),
        ),
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- цвет
def parse_color(raw: str) -> tuple[int, int, int] | None:
    value = (raw or "").strip()
    match = re.fullmatch(
        r"rgb\(\s*(\d{1,3})\s*[\s,]\s*(\d{1,3})\s*[\s,]\s*(\d{1,3})\s*\)",
        value,
        re.I,
    )
    if match:
        rgb = tuple(int(part) for part in match.groups())
        return rgb if all(0 <= part <= 255 for part in rgb) else None
    if value.startswith("#"):
        value = value[1:]
    if re.fullmatch(r"[0-9a-fA-F]{3}", value):
        return tuple(int(char * 2, 16) for char in value)  # type: ignore[return-value]
    if re.fullmatch(r"[0-9a-fA-F]{6}", value):
        return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
    parts = re.split(r"[\s,]+", value)
    if len(parts) == 3 and all(part.isdigit() for part in parts):
        rgb = tuple(int(part) for part in parts)
        return rgb if all(0 <= part <= 255 for part in rgb) else None
    return None


def color_to_hsl(rgb: tuple[int, int, int]) -> tuple[int, int, int]:
    red, green, blue = (part / 255.0 for part in rgb)
    maximum, minimum = max(red, green, blue), min(red, green, blue)
    lightness = (maximum + minimum) / 2.0
    delta = maximum - minimum
    if delta == 0:
        return 0, 0, round(lightness * 100)
    saturation = delta / (1.0 - abs(2.0 * lightness - 1.0))
    if maximum == red:
        hue = ((green - blue) / delta) % 6
    elif maximum == green:
        hue = (blue - red) / delta + 2
    else:
        hue = (red - green) / delta + 4
    return round(hue * 60) % 360, round(saturation * 100), round(lightness * 100)


def color_png(rgb: tuple[int, int, int]) -> bytes:
    """Квадрат с цветом и кодом — чтобы цвет было видно в чате."""
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (512, 512), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 12, 499, 499), fill=rgb)
    label = f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
    luminance = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255
    ink = (0, 0, 0) if luminance > 0.55 else (255, 255, 255)
    try:
        font = ImageFont.truetype(str(Path(__file__).with_name("assets") / "DejaVuSans.ttf"), 48)
    except OSError:
        font = ImageFont.load_default()
    box = draw.textbbox((0, 0), label, font=font)
    draw.text(
        ((512 - (box[2] - box[0])) / 2, (512 - (box[3] - box[1])) / 2),
        label,
        fill=ink,
        font=font,
    )
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


@router.message(Command("color", "цвет"))
async def cmd_color(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    rgb = parse_color(_payload(message))
    if rgb is None:
        await message.reply(t(lang, "tool.color.help"), parse_mode="HTML")
        return
    hex_value = f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
    hue, saturation, lightness = color_to_hsl(rgb)
    caption = t(
        lang,
        "tool.color.result",
        hex=hex_value,
        red=rgb[0],
        green=rgb[1],
        blue=rgb[2],
        hue=hue,
        saturation=saturation,
        lightness=lightness,
    )
    try:
        image = color_png(rgb)
    except (ImportError, OSError):
        image = b""
    if image:
        try:
            await message.reply_photo(
                BufferedInputFile(image, filename="color.png"),
                caption=caption,
                parse_mode="HTML",
            )
            return
        except TelegramAPIError:
            pass
    await message.reply(caption, parse_mode="HTML")


# --------------------------------------------------------------------------- QR
QR_MAX_CHARS = 1200


def qr_png(text: str) -> bytes:
    import qrcode

    code = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    code.add_data(text)
    code.make(fit=True)
    image = code.make_image(fill_color="black", back_color="white").convert("RGB")
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


@router.message(Command("qr", "кьюар", "куар"))
async def cmd_qr(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    raw = _payload(message).strip()
    if not raw:
        await message.reply(t(lang, "tool.qr.help"), parse_mode="HTML")
        return
    if len(raw) > QR_MAX_CHARS:
        await message.reply(t(lang, "tool.qr.long", limit=QR_MAX_CHARS), parse_mode="HTML")
        return
    try:
        image = qr_png(raw)
    except Exception:  # noqa: BLE001 — слишком длинный текст тоже даёт исключение
        await message.reply(t(lang, "tool.qr.bad"), parse_mode="HTML")
        return
    preview = raw[:180] + ("…" if len(raw) > 180 else "")
    try:
        await message.reply_photo(
            BufferedInputFile(image, filename="qr.png"),
            caption=t(lang, "tool.qr.caption", text=escape(preview)),
            parse_mode="HTML",
        )
    except TelegramAPIError:
        await message.reply(t(lang, "tool.qr.bad"), parse_mode="HTML")


# --------------------------------------------------------------------------- системы счисления
_BASE_ALIASES = {
    "2": 2, "bin": 2, "binary": 2, "двоичная": 2, "двійкова": 2, "двайковая": 2,
    "8": 8, "oct": 8, "octal": 8, "восьмеричная": 8, "вісімкова": 8, "васьмярковая": 8,
    "10": 10, "dec": 10, "decimal": 10, "десятичная": 10, "десяткова": 10, "дзясятковая": 10,
    "16": 16, "hex": 16, "hexadecimal": 16, "шестнадцатеричная": 16, "шістнадцяткова": 16,
    "шаснаццацьковая": 16,
}
_NUMBER_DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def parse_base_spec(raw: str) -> int | None:
    value = raw.strip().lower()
    if value in _BASE_ALIASES:
        return _BASE_ALIASES[value]
    if value.isdigit():
        number = int(value)
        if 2 <= number <= 36:
            return number
    return None


def parse_integer(raw: str, base: int | None = None) -> int:
    value = raw.strip()
    if not value or len(value) > 100:
        raise _ToolError("bad_integer")
    sign = 1
    if value[0] in "+-":
        sign = -1 if value[0] == "-" else 1
        value = value[1:]
    prefix = value[:2].lower()
    inferred = {"0x": 16, "0b": 2, "0o": 8}.get(prefix)
    if inferred is not None:
        value = value[2:]
        if base is None:
            base = inferred
        elif base != inferred:
            raise _ToolError("bad_integer")
    if base is None:
        base = 10
    if not 1 <= base <= 36 or not value or not re.fullmatch(r"[0-9A-Za-z]+", value):
        raise _ToolError("bad_integer")
    try:
        number = int(value, base)
    except ValueError as exc:
        raise _ToolError("bad_integer") from exc
    if abs(number) > 2**256:
        raise _ToolError("too_big")
    return sign * number


def format_integer(value: int, base: int) -> str:
    if not 2 <= base <= 36:
        raise _ToolError("bad_base")
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    value = abs(value)
    digits = []
    while value:
        value, remainder = divmod(value, base)
        digits.append(_NUMBER_DIGITS[remainder])
    return sign + "".join(reversed(digits))


def _base_result(lang: str, value: int) -> str:
    return t(
        lang,
        "tool.base.result",
        dec=format_integer(value, 10),
        hex=format_integer(value, 16),
        binary=format_integer(value, 2),
        octal=format_integer(value, 8),
    )


@router.message(Command("base", "база"))
async def cmd_base(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    tokens = _payload(message).split()
    if not 1 <= len(tokens) <= 3:
        await message.reply(t(lang, "tool.base.help"), parse_mode="HTML")
        return
    source_base: int | None
    target_base: int | None = None
    raw = tokens[0]
    if len(tokens) == 3:
        source_base = parse_base_spec(tokens[1])
        target_base = parse_base_spec(tokens[2])
        if source_base is None or target_base is None:
            await message.reply(t(lang, "tool.base.help"), parse_mode="HTML")
            return
    elif len(tokens) == 2:
        source_base = parse_base_spec(tokens[1])
        if source_base is None:
            await message.reply(t(lang, "tool.base.help"), parse_mode="HTML")
            return
    else:
        source_base = None
    try:
        value = parse_integer(raw, source_base)
    except _ToolError:
        await message.reply(t(lang, "tool.base.bad"), parse_mode="HTML")
        return
    text = _base_result(lang, value)
    if target_base is not None:
        text += "\n" + t(
            lang,
            "tool.base.converted",
            base=target_base,
            value=escape(format_integer(value, target_base)),
        )
    await message.reply(text, parse_mode="HTML")


# --------------------------------------------------------------------------- URL
def url_encode(text: str) -> str:
    return urllib.parse.quote_plus(text, safe="")


def url_decode(text: str) -> str:
    if re.search(r"%(?![0-9A-Fa-f]{2})", text):
        raise _ToolError("bad_url")
    return urllib.parse.unquote_plus(text)


@router.message(Command("url"))
async def cmd_url(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    raw = _payload(message).strip()
    if not raw:
        await message.reply(t(lang, "tool.url.help"), parse_mode="HTML")
        return
    mode, _, rest = raw.partition(" ")
    mode = mode.lower()
    decode_mode = mode in {"decode", "dec", "декод", "раскодируй"}
    if decode_mode:
        value = rest.strip()
        if not value:
            await message.reply(t(lang, "tool.url.help"), parse_mode="HTML")
            return
        try:
            decoded = url_decode(value)
        except _ToolError:
            await message.reply(t(lang, "tool.url.bad"), parse_mode="HTML")
            return
        await message.reply(
            t(lang, "tool.url.decoded", value=escape(decoded[:1500])), parse_mode="HTML"
        )
        return
    if mode in {"encode", "enc", "код", "закодируй"} and rest.strip():
        raw = rest.strip()
    await message.reply(
        t(lang, "tool.url.encoded", value=escape(url_encode(raw)[:1500])),
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- информация
@router.message(Command("id"))
async def cmd_id(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    reply = ""
    replied = message.reply_to_message
    if replied is not None and replied.from_user is not None:
        target = replied.from_user
        name = target.full_name or str(target.id)
        reply = t(
            lang, "id.reply", name=escape(name), user_id=target.id
        )
    await message.reply(
        t(
            lang,
            "id.result",
            user_id=user.id if user else "—",
            chat_id=message.chat.id,
            reply=reply,
        ),
        parse_mode="HTML",
    )


@router.message(Command("ping", "пинг"))
async def cmd_ping(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    started = time.perf_counter()
    status = await message.reply(t(lang, "ping.checking"))
    elapsed = (time.perf_counter() - started) * 1000
    now = datetime.now(timezone.utc)
    text = t(
        lang,
        "ping.result",
        ms=f"{elapsed:.0f}",
        time=now.strftime("%H:%M:%S UTC"),
    )
    try:
        await status.edit_text(text, parse_mode="HTML")
    except TelegramAPIError:
        # В канале бот может не иметь права редактировать: лучше убрать
        # служебное «Пингую…», чем оставить его висеть.
        with contextlib.suppress(TelegramAPIError):
            await status.delete()


@router.message(Command("time", "время"))
async def cmd_time(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    now = datetime.now(timezone.utc)
    msk = now + timedelta(hours=3)
    await message.reply(
        t(
            lang,
            "time.result",
            utc=now.strftime("%H:%M"),
            msk=msk.strftime("%H:%M"),
            date=msk.strftime("%d.%m.%Y"),
        ),
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- дела и статистика
async def _todo_load(store: Store, user_id: int) -> list[str]:
    raw = await store.get_setting(f"todo:{user_id}")
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [str(item)[:TODO_ITEM_CHARS] for item in data if str(item).strip()][:TODO_LIMIT]


async def _todo_save(store: Store, user_id: int, items: list[str]) -> None:
    await store.set_setting(f"todo:{user_id}", json.dumps(items, ensure_ascii=False))


def _todo_lines(items: list[str]) -> str:
    return "\n".join(f"{index}. {escape(item)}" for index, item in enumerate(items, 1))


@router.message(Command("todo", "дела", "задачи"))
async def cmd_todo(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else normalize_lang(settings.default_lang)
    if not await _private_or_hint(message, lang, settings) or user is None:
        return
    await store.ensure_user(user.id, user.username, user.first_name)
    raw = _arg(message)
    action, _, rest = raw.partition(" ")
    action = action.strip().lower()
    rest = rest.strip()
    items = await _todo_load(store, user.id)

    if not action or action in {"list", "список", "все"}:
        if not items:
            await message.reply(t(lang, "todo.empty"))
        else:
            await message.reply(
                t(lang, "todo.list", count=len(items), items=_todo_lines(items)),
                parse_mode="HTML",
            )
        return

    if action in {"add", "добавь", "добавить", "+"}:
        if not raw.split(maxsplit=1)[1:]:
            await message.reply(t(lang, "todo.help"))
            return
        if len(items) >= TODO_LIMIT:
            await message.reply(t(lang, "todo.full", limit=TODO_LIMIT))
            return
        items.append(rest[:TODO_ITEM_CHARS])
        await _todo_save(store, user.id, items)
        await message.reply(
            t(lang, "todo.added", item=escape(rest[:TODO_ITEM_CHARS])),
            parse_mode="HTML",
        )
        return

    if action in {"done", "del", "delete", "готово", "удали", "удалить", "-"}:
        try:
            index = int(rest)
        except ValueError:
            await message.reply(t(lang, "todo.help"))
            return
        if not 1 <= index <= len(items):
            await message.reply(t(lang, "todo.bad_index"))
            return
        removed = items.pop(index - 1)
        await _todo_save(store, user.id, items)
        await message.reply(
            t(lang, "todo.done", item=escape(removed)), parse_mode="HTML"
        )
        return

    if action in {"clear", "очисти", "сброс"}:
        await _todo_save(store, user.id, [])
        await message.reply(t(lang, "todo.cleared"))
        return

    # Всё остальное считаем новым делом: /todo купить хлеб.
    if len(items) >= TODO_LIMIT:
        await message.reply(t(lang, "todo.full", limit=TODO_LIMIT))
        return
    items.append(raw[:TODO_ITEM_CHARS])
    await _todo_save(store, user.id, items)
    await message.reply(
        t(lang, "todo.added", item=escape(raw[:TODO_ITEM_CHARS])), parse_mode="HTML"
    )


@router.message(Command("stats", "стата", "статистика"))
async def cmd_stats(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else normalize_lang(settings.default_lang)
    if not await _private_or_hint(message, lang, settings) or user is None:
        return
    await store.ensure_user(user.id, user.username, user.first_name)
    card = await store.user_card(user.id) or {}
    wallet = await store.wallet_snapshot(user.id)
    streak = await store.bonus_streak(user.id)
    invites = await store.referral_count(user.id)
    await message.reply(
        t(
            lang,
            "stats.body",
            used=card.get("used_today", 0),
            total=card.get("total_requests", 0),
            balance=format_usd(wallet["balance_cents"]),
            spent=format_usd(wallet["spent_cents"]),
            spent_today=format_usd(wallet["spent_today_cents"]),
            text_cost=format_usd(TEXT_COST_CENTS), image_cost=format_usd(IMAGE_COST_CENTS),
            streak=streak,
            invites=invites,
        ),
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- учебные ИИ-команды
_TRANSLATE_TARGETS = {
    "ru": "ru",
    "рус": "ru",
    "русский": "ru",
    "uk": "uk",
    "укр": "uk",
    "украинский": "uk",
    "be": "be",
    "бел": "be",
    "en": "en",
    "англ": "en",
    "английский": "en",
    "de": "de",
    "нем": "de",
    "немецкий": "de",
    "fr": "fr",
    "франц": "fr",
    "es": "es",
    "исп": "es",
    "it": "it",
    "итал": "it",
    "pl": "pl",
    "польск": "pl",
    "tr": "tr",
    "турец": "tr",
    "zh": "zh",
    "кит": "zh",
    "ja": "ja",
    "яп": "ja",
    "ko": "ko",
    "кор": "ko",
    "ar": "ar",
    "араб": "ar",
}

_LANG_FULL = {
    "ru": "русский",
    "uk": "украинский",
    "be": "белорусский",
    "en": "английский",
    "de": "немецкий",
    "fr": "французский",
    "es": "испанский",
    "it": "итальянский",
    "pl": "польский",
    "tr": "турецкий",
    "zh": "китайский",
    "ja": "японский",
    "ko": "корейский",
    "ar": "арабский",
}


@router.message(Command("translate", "перевод", "переведи"))
async def cmd_translate(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    user = message.from_user
    if user is None:
        return
    lang = await _lang(store, settings, user.id)
    raw = _payload(message)
    if not raw:
        await _need_text(message, lang)
        return
    target = lang
    first, _, tail = raw.partition(" ")
    if first.lower() in _TRANSLATE_TARGETS and tail.strip():
        target = _TRANSLATE_TARGETS[first.lower()]
        raw = tail.strip()
    instruction = (
        f"Переведи текст на {_LANG_FULL.get(target, target)} язык. "
        "Верни только перевод: без пояснений, заголовков, кавычек и списка "
        "языков. Сохрани абзацы, списки и форматирование оригинала."
    )
    from handlers import answer_with_ai

    await answer_with_ai(
        message,
        bot=bot,
        store=store,
        settings=settings,
        ai=ai,
        question=raw,
        instruction=instruction,
        use_history=False,
    )


@router.message(Command("summary", "кратко", "пересказ"))
async def cmd_summary(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    user = message.from_user
    if user is None:
        return
    lang = await _lang(store, settings, user.id)
    raw = _payload(message)
    if not raw:
        await _need_text(message, lang)
        return
    instruction = (
        "Сделай краткий пересказ текста: 3–5 коротких пунктов с главным и один "
        "вывод в конце. Пиши на языке текста. Не выдумывай факты, которых нет "
        "в тексте."
    )
    from handlers import answer_with_ai

    await answer_with_ai(
        message,
        bot=bot,
        store=store,
        settings=settings,
        ai=ai,
        question=raw,
        instruction=instruction,
        use_history=False,
    )


@router.message(Command("explain", "объясни"))
async def cmd_explain(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    user = message.from_user
    if user is None:
        return
    lang = await _lang(store, settings, user.id)
    raw = _payload(message)
    if not raw:
        await _need_text(message, lang)
        return
    instruction = (
        "Объясни это простыми словами, как для школьника: по шагам, с одним "
        "бытовым примером и коротким итогом. Пиши на языке текста. Без воды и "
        "без повторения условия."
    )
    from handlers import answer_with_ai

    await answer_with_ai(
        message,
        bot=bot,
        store=store,
        settings=settings,
        ai=ai,
        question=raw,
        instruction=instruction,
        use_history=False,
    )


@router.message(Command("quiz", "квиз", "вопросы"))
async def cmd_quiz(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    user = message.from_user
    if user is None:
        return
    lang = await _lang(store, settings, user.id)
    topic = _payload(message)
    if not topic:
        await message.reply(t(lang, "quiz.help"))
        return
    instruction = (
        "Составь тренировочный тест по теме: 5 вопросов, у каждого 4 варианта "
        "ответа (A–D). В конце отдельным блоком дай ключ: номер — правильная "
        "буква и одно короткое пояснение. Пиши на языке темы."
    )
    from handlers import answer_with_ai

    await answer_with_ai(
        message,
        bot=bot,
        store=store,
        settings=settings,
        ai=ai,
        question=topic,
        instruction=instruction,
        use_history=False,
    )


# --------------------------------------------------------------------------- ИИ-помощники
async def _ai_command(
    message: Message,
    bot: Bot,
    store: Store,
    settings: Settings,
    ai: AIClient,
    *,
    instruction: str,
    help_key: str,
    kind: str,
) -> None:
    """Запускает ИИ-команду с общей проверкой текста и списанием баланса."""
    user = message.from_user
    if user is None:
        return
    lang = await _lang(store, settings, user.id)
    raw = _payload(message)
    if not raw:
        await message.reply(t(lang, help_key), parse_mode="HTML")
        return
    from handlers import answer_with_ai

    await answer_with_ai(
        message,
        bot=bot,
        store=store,
        settings=settings,
        ai=ai,
        question=raw,
        instruction=instruction,
        kind=kind,
        use_history=False,
    )


@router.message(Command("rewrite", "перепиши", "улучши"))
async def cmd_rewrite(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    await _ai_command(
        message,
        bot,
        store,
        settings,
        ai,
        instruction=(
            "Перепиши текст: сохрани все факты и смысл, сделай формулировки яснее "
            "и естественнее, убери повторы и канцелярит. Сначала дай готовый "
            "вариант, затем коротко перечисли 3–5 главных правок. Не добавляй "
            "новых фактов и не меняй язык текста."
        ),
        help_key="tool.rewrite.help",
        kind="rewrite",
    )


@router.message(Command("proofread", "проверь_текст", "орфография"))
async def cmd_proofread(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    await _ai_command(
        message,
        bot,
        store,
        settings,
        ai,
        instruction=(
            "Проверь текст на орфографию, пунктуацию и грамматику. Верни "
            "исправленный текст, затем список правок в формате «Было → Стало — "
            "почему». Не меняй стиль и смысл без необходимости, не добавляй "
            "новых фактов. Если ошибок нет — так и скажи."
        ),
        help_key="tool.proofread.help",
        kind="proofread",
    )


@router.message(Command("email", "письмо"))
async def cmd_email(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    await _ai_command(
        message,
        bot,
        store,
        settings,
        ai,
        instruction=(
            "Составь письмо по описанию. Дай тему письма, приветствие, основной "
            "текст на 2–4 коротких абзаца и подпись. Тон вежливый и деловой, без "
            "воды. Пиши на языке описания. Не выдумывай имена, адреса и контакты: "
            "если их нет, оставь понятные placeholder-ы в квадратных скобках."
        ),
        help_key="tool.email.help",
        kind="email",
    )


@router.message(Command("plan", "план"))
async def cmd_plan(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    await _ai_command(
        message,
        bot,
        store,
        settings,
        ai,
        instruction=(
            "Составь реалистичный план достижения цели: этапы по порядку, "
            "ориентировочные сроки, критерий готовности каждого этапа и первые "
            "три действия на сегодня. Учитывай нехватку времени и возможные "
            "сбои; не обещай невозможного. Пиши на языке цели."
        ),
        help_key="tool.plan.help",
        kind="plan",
    )


@router.message(Command("ideas", "идеи"))
async def cmd_ideas(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    await _ai_command(
        message,
        bot,
        store,
        settings,
        ai,
        instruction=(
            "Предложи 10 разных идей по теме. Каждая — одна короткая строка с "
            "пояснением. Смешай практичные, недорогие и неожиданные варианты, "
            "без повторов и вступлений. Пиши на языке темы."
        ),
        help_key="tool.ideas.help",
        kind="ideas",
    )


@router.message(Command("outline", "структура"))
async def cmd_outline(
    message: Message, bot: Bot, store: Store, settings: Settings, ai: AIClient
) -> None:
    await _ai_command(
        message,
        bot,
        store,
        settings,
        ai,
        instruction=(
            "Составь структуру текста, доклада или эссе по теме: введение, "
            "3–5 разделов с тезисами и аргументами, вывод. Дай два варианта: "
            "краткий и развёрнутый. Пиши на языке темы, без готового текста."
        ),
        help_key="tool.outline.help",
        kind="outline",
    )


# --------------------------------------------------------------------------- опросы
@router.message(Command("poll", "опрос"))
async def cmd_poll(message: Message, store: Store, settings: Settings) -> None:
    """`/poll Вопрос | вариант | вариант` и `/poll -m ...` для нескольких ответов."""
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else normalize_lang(settings.default_lang)
    raw = _arg(message)
    multiple = False
    lowered = raw.lower()
    if lowered.startswith("-m ") or lowered.startswith("--multi "):
        multiple = True
        raw = raw.split(maxsplit=1)[1] if " " in raw else ""
    if not raw:
        await message.reply(t(lang, "poll.help"), parse_mode="HTML")
        return
    chunks = [part.strip() for part in raw.split("|")]
    question = chunks[0][:300]
    options = [part[:100] for part in chunks[1:] if part][:10]
    if len(options) < 2 or not question:
        await message.reply(t(lang, "poll.error"), parse_mode="HTML")
        return
    try:
        await message.bot.send_poll(
            chat_id=message.chat.id,
            question=question,
            options=options,
            is_anonymous=True,
            allows_multiple_answers=multiple,
        )
    except TelegramAPIError:
        await message.reply(t(lang, "poll.error"), parse_mode="HTML")


# --------------------------------------------------------------------------- карточки
CARD_LIMIT = 100
CARD_ITEM_CHARS = 400


async def _card_owner(message: Message) -> int:
    """В канале автора нет: карточки канала живут под его chat_id."""
    return message.from_user.id if message.from_user else message.chat.id


async def _cards_load(store: Store, owner: int) -> list[dict]:
    raw = await store.get_setting(f"card:{owner}")
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    cards: list[dict] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        question = str(row.get("q") or "").strip()
        answer = str(row.get("a") or "").strip()
        if question and answer:
            cards.append({"q": question[:CARD_ITEM_CHARS], "a": answer[:CARD_ITEM_CHARS]})
    return cards[:CARD_LIMIT]


async def _cards_save(store: Store, owner: int, cards: list[dict]) -> None:
    key = f"card:{owner}"
    if not cards:
        await store.delete_setting(key)
        return
    await store.set_setting(key, json.dumps(cards, ensure_ascii=False))


def _card_keyboard(lang: str, owner: int, index: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="👀 " + t(lang, "card.show_button"),
                    callback_data=f"card:a:{owner}:{index}",
                )
            ]
        ]
    )


async def _send_random_card(
    message: Message, store: Store, settings: Settings, lang: str, owner: int
) -> None:
    cards = await _cards_load(store, owner)
    if not cards:
        await message.reply(t(lang, "card.empty"), parse_mode="HTML")
        return
    index = random.randrange(len(cards))
    card = cards[index]
    await message.reply(
        t(lang, "card.show", id=index + 1, question=escape(card["q"])),
        parse_mode="HTML",
        reply_markup=_card_keyboard(lang, owner, index),
    )


@router.message(Command("cards", "карточки"))
async def cmd_cards(message: Message, store: Store, settings: Settings) -> None:
    owner = await _card_owner(message)
    lang = await _lang(store, settings, owner)
    cards = await _cards_load(store, owner)
    if not cards:
        await message.reply(t(lang, "card.empty"), parse_mode="HTML")
        return
    items = "\n".join(
        t(lang, "card.item", id=index, question=escape(card["q"]))
        for index, card in enumerate(cards, 1)
    )
    await message.reply(
        t(lang, "card.list", count=len(cards), items=items), parse_mode="HTML"
    )


@router.message(Command("card", "карточка"))
async def cmd_card(message: Message, store: Store, settings: Settings) -> None:
    owner = await _card_owner(message)
    lang = await _lang(store, settings, owner)
    raw = _arg(message)
    if not raw:
        await _send_random_card(message, store, settings, lang, owner)
        return
    action, _, rest = raw.partition(" ")
    action = action.strip().lower()
    rest = rest.strip()
    cards = await _cards_load(store, owner)

    if action in {"add", "добавь", "добавить", "+"}:
        if "|" not in rest:
            await message.reply(t(lang, "card.need_both"), parse_mode="HTML")
            return
        question, _, answer = rest.partition("|")
        question, answer = question.strip(), answer.strip()
        if not question or not answer:
            await message.reply(t(lang, "card.need_both"), parse_mode="HTML")
            return
        if len(cards) >= CARD_LIMIT:
            await message.reply(t(lang, "card.full", limit=CARD_LIMIT), parse_mode="HTML")
            return
        cards.append(
            {"q": question[:CARD_ITEM_CHARS], "a": answer[:CARD_ITEM_CHARS]}
        )
        await _cards_save(store, owner, cards)
        await message.reply(
            t(lang, "card.added", id=len(cards), question=escape(question[:CARD_ITEM_CHARS])),
            parse_mode="HTML",
        )
        return

    if action in {"del", "delete", "удали", "удалить", "-"}:
        try:
            index = int(rest)
        except ValueError:
            await message.reply(t(lang, "card.del_help"), parse_mode="HTML")
            return
        if not 1 <= index <= len(cards):
            await message.reply(t(lang, "card.not_found", id=index), parse_mode="HTML")
            return
        cards.pop(index - 1)
        await _cards_save(store, owner, cards)
        await message.reply(t(lang, "card.deleted", id=index), parse_mode="HTML")
        return

    if action in {"clear", "очисти", "сброс"}:
        await _cards_save(store, owner, [])
        await message.reply(t(lang, "card.cleared"), parse_mode="HTML")
        return

    # `/card Вопрос | Ответ` — короткий путь вместо `add`.
    if "|" in raw:
        question, _, answer = raw.partition("|")
        question, answer = question.strip(), answer.strip()
        if not question or not answer:
            await message.reply(t(lang, "card.need_both"), parse_mode="HTML")
            return
        if len(cards) >= CARD_LIMIT:
            await message.reply(t(lang, "card.full", limit=CARD_LIMIT), parse_mode="HTML")
            return
        cards.append(
            {"q": question[:CARD_ITEM_CHARS], "a": answer[:CARD_ITEM_CHARS]}
        )
        await _cards_save(store, owner, cards)
        await message.reply(
            t(lang, "card.added", id=len(cards), question=escape(question[:CARD_ITEM_CHARS])),
            parse_mode="HTML",
        )
        return

    await message.reply(t(lang, "card.help"), parse_mode="HTML")


@router.callback_query(F.data.startswith("card:a:"))
async def cb_card_answer(
    callback: CallbackQuery, store: Store, settings: Settings
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 4 or not parts[2].lstrip("-").isdigit() or not parts[3].isdigit():
        await callback.answer()
        return
    owner, index = int(parts[2]), int(parts[3])
    lang = await _lang(store, settings, owner)
    cards = await _cards_load(store, owner)
    if not 0 <= index < len(cards):
        await callback.answer(t(lang, "card.not_found", id=index + 1), show_alert=True)
        return
    card = cards[index]
    text = (
        t(lang, "card.show", id=index + 1, question=escape(card["q"]))
        + "\n\n"
        + t(lang, "card.answer", answer=escape(card["a"]))
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔄 " + t(lang, "card.next_button"),
                    callback_data=f"card:r:{owner}",
                )
            ]
        ]
    )
    with contextlib.suppress(TelegramAPIError):
        await callback.message.edit_text(
            text, parse_mode="HTML", reply_markup=keyboard
        )
    await callback.answer()


@router.callback_query(F.data.startswith("card:r:"))
async def cb_card_next(
    callback: CallbackQuery, store: Store, settings: Settings
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or not parts[2].lstrip("-").isdigit():
        await callback.answer()
        return
    owner = int(parts[2])
    lang = await _lang(store, settings, owner)
    cards = await _cards_load(store, owner)
    if not cards:
        await callback.answer(t(lang, "card.empty"), show_alert=True)
        return
    index = random.randrange(len(cards))
    card = cards[index]
    with contextlib.suppress(TelegramAPIError):
        await callback.message.edit_text(
            t(lang, "card.show", id=index + 1, question=escape(card["q"])),
            parse_mode="HTML",
            reply_markup=_card_keyboard(lang, owner, index),
        )
    await callback.answer()


# --------------------------------------------------------------------------- справка
@router.message(Command("tools", "инструменты"))
async def cmd_tools(message: Message, store: Store, settings: Settings) -> None:
    user = message.from_user
    lang = await _lang(store, settings, user.id) if user else settings.default_lang
    await message.reply(t(lang, "tools.help"), parse_mode="HTML")


# --------------------------------------------------------------------------- каналы
# В канал пишут только администраторы, поэтому утилиты безопасны и там:
# считалка, генераторы, ID канала, пинг. Личные команды (todo/stats/password)
# в канал не регистрируем — они подскажут написать в личку.
_CHANNEL_COMMANDS: tuple[tuple[object, tuple[str, ...]], ...] = (
    (cmd_calc, ("calc", "math", "кальк", "посчитай")),
    (cmd_random, ("random", "рандом", "случайное")),
    (cmd_coin, ("coin", "монетка", "орёл")),
    (cmd_dice, ("dice", "кубик", "кости")),
    (cmd_uuid, ("uuid",)),
    (cmd_hash, ("hash", "хеш")),
    (cmd_base64, ("base64", "б64")),
    (cmd_convert, ("convert", "unit", "конверт", "единицы")),
    (cmd_date, ("date", "timestamp", "дата", "таймштамп")),
    (cmd_color, ("color", "цвет")),
    (cmd_qr, ("qr", "кьюар", "куар")),
    (cmd_base, ("base", "база")),
    (cmd_url, ("url",)),
    (cmd_count, ("count", "счёт", "счет")),
    (cmd_id, ("id",)),
    (cmd_ping, ("ping", "пинг")),
    (cmd_time, ("time", "время")),
    (cmd_poll, ("poll", "опрос")),
    (cmd_card, ("card", "карточка")),
    (cmd_cards, ("cards", "карточки")),
    (cmd_tools, ("tools", "инструменты", "help", "помощь")),
    # Личные команды в канале не выполняются, но вежливо зовут в личку.
    (cmd_password, ("password", "пароль")),
    (cmd_todo, ("todo", "дела", "задачи")),
    (cmd_stats, ("stats", "стата", "статистика")),
)

for _handler, _commands in _CHANNEL_COMMANDS:
    router.channel_post(Command(*_commands))(_handler)
