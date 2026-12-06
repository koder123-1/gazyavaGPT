"""Локализация интерфейса: русский, украинский, белорусский, английский.

Правило: ответы ИИ идут на языке задания, а интерфейс — на выбранном языке.
Пропущенный ключ автоматически берётся из русского, чтобы бот никогда не молчал.
"""

from __future__ import annotations

import re

from billing import REQUEST_CREDIT_CENTS, format_usd

LANGS = ("ru", "uk", "be", "en")
LANG_NAMES = {"ru": "Русский", "uk": "Українська", "be": "Беларуская", "en": "English"}
LANG_FLAGS = {"ru": "🇷🇺", "uk": "🇺🇦", "be": "🇧🇾", "en": "🇬🇧"}
LANG_HUMAN = {
    "ru": "русский",
    "uk": "украинский",
    "be": "белорусский",
    "en": "английский",
}

TR: dict[str, dict[str, str]] = {
    "wallet.start": {
        "ru": "💵 Баланс: <b>{balance}</b>\nКаждому пользователю один раз начисляется {initial} внутренних кредитов. Ответ ИИ — {text_cost}, картинка — {image_cost}.\nБаланс не сгорает, дневной квоты нет. Это кредит для бота, вывести его в деньги нельзя.",
        "uk": "💵 Баланс: <b>{balance}</b>\nКожному користувачу один раз нараховується {initial} внутрішніх кредитів. Відповідь ШІ — {text_cost}, картинка — {image_cost}.\nБаланс не згорає, денної квоти немає. Це кредит для бота, вивести його в гроші не можна.",
        "be": "💵 Баланс: <b>{balance}</b>\nКожнаму карыстальніку адзін раз налічваецца {initial} унутраных крэдытаў. Адказ ШІ — {text_cost}, малюнак — {image_cost}.\nБаланс не згарае, дзённай квоты няма. Гэта крэдыт для бота, вывесці яго ў грошы нельга.",
        "en": "💵 Balance: <b>{balance}</b>\nEvery user receives {initial} in app credit once. AI answer: {text_cost}; image: {image_cost}.\nCredit never expires and there is no daily quota. It is for use in the bot and cannot be withdrawn as cash.",
    },
    "wallet.help": {
        "ru": "<b>Баланс</b>\nСтартовые {initial} начисляются каждому один раз. Ответ ИИ, включая платные модели, — {text_cost}; генерация или редактирование картинки — {image_cost}. Дневной квоты нет, баланс не сгорает. При ошибке списание возвращается. Приветствия и утилиты без ИИ бесплатны.\nЭто внутренние кредиты без вывода в деньги. Баланс — /me, пополнение — /buy.\n\n",
        "uk": "<b>Баланс</b>\nСтартові {initial} нараховуються кожному один раз. Відповідь ШІ, включно з платними моделями, — {text_cost}; генерація або редагування картинки — {image_cost}. Денної квоти немає, баланс не згорає. При помилці списання повертається. Привітання й утиліти без ШІ безкоштовні.\nЦе внутрішні кредити без виведення в гроші. Баланс — /me, поповнення — /buy.\n\n",
        "be": "<b>Баланс</b>\nСтартавыя {initial} налічваюцца кожнаму адзін раз. Адказ ШІ, у тым ліку платных мадэляў, — {text_cost}; генерацыя або рэдагаванне малюнка — {image_cost}. Дзённай квоты няма, баланс не згарае. Пры памылцы спісанне вяртаецца. Прывітанні і ўтыліты без ШІ бясплатныя.\nГэта ўнутраныя крэдыты без вываду ў грошы. Баланс — /me, папаўненне — /buy.\n\n",
        "en": "<b>Balance</b>\nEvery user gets {initial} in starting credit once. Each AI answer, including paid models, costs {text_cost}; image generation or editing costs {image_cost}. No daily quota or expiry. Failed operations are refunded. Greetings and tools without AI are free.\nThis is app credit with no cash withdrawal. Balance: /me. Top up: /buy.\n\n",
    },
    "promo.ok": {
        "ru": "🎉 Промокод <code>{code}</code> активирован!\nНачислено: <b>+{amount}</b>\nБаланс: <b>{balance}</b>.",
        "uk": "🎉 Промокод <code>{code}</code> активовано!\nНараховано: <b>+{amount}</b>\nБаланс: <b>{balance}</b>.",
        "be": "🎉 Промокод <code>{code}</code> актываваны!\nНалічана: <b>+{amount}</b>\nБаланс: <b>{balance}</b>.",
        "en": "🎉 Promo code <code>{code}</code> activated!\nAdded: <b>+{amount}</b>\nBalance: <b>{balance}</b>.",
    },
    "pay.menu": {
        "ru": "⭐ <b>Пополнение внутреннего баланса</b>\n\nБаланс: <b>{balance}</b>\n\n{packages}\n\nСвоя сумма: <b>1 ⭐ = {rate}</b> внутренних кредитов (от {minimum} до {maximum} ⭐).\nОтвет ИИ — {text_cost}, картинка — {image_cost}. Баланс не сгорает, дневной квоты нет. Это внутренний кредит без вывода в деньги.\n\n<i>Оплачивая, ты принимаешь условия покупки.</i>",
        "uk": "⭐ <b>Поповнення внутрішнього балансу</b>\n\nБаланс: <b>{balance}</b>\n\n{packages}\n\nСвоя сума: <b>1 ⭐ = {rate}</b> внутрішніх кредитів (від {minimum} до {maximum} ⭐).\nВідповідь ШІ — {text_cost}, картинка — {image_cost}. Баланс не згорає, денної квоти немає. Це внутрішній кредит без виведення в гроші.\n\n<i>Оплачуючи, ти приймаєш умови покупки.</i>",
        "be": "⭐ <b>Папаўненне ўнутранага балансу</b>\n\nБаланс: <b>{balance}</b>\n\n{packages}\n\nСвая сума: <b>1 ⭐ = {rate}</b> унутраных крэдытаў (ад {minimum} да {maximum} ⭐).\nАдказ ШІ — {text_cost}, малюнак — {image_cost}. Баланс не згарае, дзённай квоты няма. Гэта ўнутраны крэдыт без вываду ў грошы.\n\n<i>Аплачваючы, ты прымаеш умовы пакупкі.</i>",
        "en": "⭐ <b>Top up app balance</b>\n\nBalance: <b>{balance}</b>\n\n{packages}\n\nCustom amount: <b>1 ⭐ = {rate}</b> app credit ({minimum}–{maximum} ⭐).\nAI answer: {text_cost}; image: {image_cost}. Credit never expires and there is no daily quota. Credit cannot be withdrawn as cash.\n\n<i>Payment means you accept the purchase terms.</i>",
    },
    "pay.terms": {
        "ru": "<b>Условия покупки</b>\n\n• Вы покупаете внутренние кредиты для {bot}. Знак $ — единица внутреннего баланса, кредит нельзя вывести или обменять на деньги.\n• Каждый пользователь получает {initial} стартового кредита один раз. Баланс не сгорает, дневной квоты нет.\n• Ответ любой модели, включая открытые за Stars, — {text_cost}. Генерация или редактирование картинки — {image_cost}. При ошибке списание возвращается.\n• Оплата — Telegram Stars. Курс: 1 ⭐ = {rate} внутренних кредитов. Суммы пакетов указаны до оплаты.\n• Если включена обязательная подписка, нужно вступить в указанный канал.\n• Вопросы и возврат Stars — /paysupport. При возврате купленный кредит списывается с баланса.\n\nОплачивая, вы принимаете эти условия.",
        "uk": "<b>Умови покупки</b>\n\n• Ви купуєте внутрішні кредити для {bot}. Знак $ — одиниця внутрішнього балансу, кредит не можна вивести чи обміняти на гроші.\n• Кожен користувач отримує {initial} стартового кредиту один раз. Баланс не згорає, денної квоти немає.\n• Відповідь будь-якої моделі, включно з відкритими за Stars, — {text_cost}. Генерація або редагування картинки — {image_cost}. При помилці списання повертається.\n• Оплата — Telegram Stars. Курс: 1 ⭐ = {rate} внутрішніх кредитів. Суми пакетів указано до оплати.\n• Якщо ввімкнено обов'язкову підписку, потрібно вступити до вказаного каналу.\n• Питання й повернення Stars — /paysupport. При поверненні куплений кредит списується з балансу.\n\nОплачуючи, ви приймаєте ці умови.",
        "be": "<b>Умовы пакупкі</b>\n\n• Вы купляеце ўнутраныя крэдыты для {bot}. Знак $ — адзінка ўнутранага балансу, крэдыт нельга вывесці ці абмяняць на грошы.\n• Кожны карыстальнік атрымлівае {initial} стартавага крэдыту адзін раз. Баланс не згарае, дзённай квоты няма.\n• Адказ любой мадэлі, у тым ліку адкрытых за Stars, — {text_cost}. Генерацыя або рэдагаванне малюнка — {image_cost}. Пры памылцы спісанне вяртаецца.\n• Аплата — Telegram Stars. Курс: 1 ⭐ = {rate} унутраных крэдытаў. Сумы пакетаў пазначаны да аплаты.\n• Калі ўключана абавязковая падпіска, трэба ўступіць у пазначаны канал.\n• Пытанні і вяртанне Stars — /paysupport. Пры вяртанні набыты крэдыт спісваецца з балансу.\n\nАплачваючы, вы прымаеце гэтыя ўмовы.",
        "en": "<b>Purchase terms</b>\n\n• You buy app credit for {bot}. The $ sign is a unit of app balance. Credit cannot be withdrawn or exchanged for cash.\n• Every user gets {initial} in starting credit once. No expiry or daily quota.\n• Each answer on any model, including models unlocked with Stars, costs {text_cost}. Image generation or editing costs {image_cost}. Failed operations are refunded.\n• Payment is in Telegram Stars. Rate: 1 ⭐ = {rate} app credit. Package amounts are shown before payment.\n• If channel membership is required, you must join the specified channel.\n• Questions and Stars refunds: /paysupport. Refunded purchases have their credit removed from the app balance.\n\nBy paying, you accept these terms.",
    },
    "pay.custom": {
        "ru": "✏️ Сколько Stars потратить? От {minimum} до {maximum}.\n1 ⭐ = {rate} внутренних кредитов.\nПришли число звёзд, например <code>40</code>.",
        "uk": "✏️ Скільки Stars витратити? Від {minimum} до {maximum}.\n1 ⭐ = {rate} внутрішніх кредитів.\nНадішли число зірок, наприклад <code>40</code>.",
        "be": "✏️ Колькі Stars патраціць? Ад {minimum} да {maximum}.\n1 ⭐ = {rate} унутраных крэдытаў.\nДашлі лік зорак, напрыклад <code>40</code>.",
        "en": "✏️ How many Stars? {minimum}–{maximum}.\n1 ⭐ = {rate} app credit.\nSend the number of Stars, for example <code>40</code>.",
    },
    "pay.custom_button": {
        "ru": "✏️ Своя сумма Stars", "uk": "✏️ Своя сума Stars",
        "be": "✏️ Свая сума Stars", "en": "✏️ Custom Stars amount",
    },
    "pay.invoice_title": {
        "ru": "{amount} — баланс {bot}", "uk": "{amount} — баланс {bot}",
        "be": "{amount} — баланс {bot}", "en": "{amount} — {bot} credit",
    },
    "pay.invoice_desc": {
        "ru": "{amount} внутренних кредитов за {stars} ⭐. Не сгорают, без дневной квоты. Используются в боте, без вывода в деньги.",
        "uk": "{amount} внутрішніх кредитів за {stars} ⭐. Не згорають, без денної квоти. Для використання в боті, без виведення в гроші.",
        "be": "{amount} унутраных крэдытаў за {stars} ⭐. Не згараюць, без дзённай квоты. Для выкарыстання ў боце, без вываду ў грошы.",
        "en": "{amount} in app credit for {stars} ⭐. No expiry or daily quota. For use in the bot; no cash withdrawal.",
    },
    "pay.model_desc": {
        "ru": "Разовое открытие модели {model} за {stars} ⭐. Без подписки. Каждый ответ стоит {cost} с внутреннего баланса.",
        "uk": "Разове відкриття моделі {model} за {stars} ⭐. Без підписки. Кожна відповідь коштує {cost} із внутрішнього балансу.",
        "be": "Разавае адкрыццё мадэлі {model} за {stars} ⭐. Без падпіскі. Кожны адказ каштуе {cost} з унутранага балансу.",
        "en": "One-time unlock of {model} for {stars} ⭐. No subscription. Each answer costs {cost} from your app balance.",
    },
    "pay.model_paid": {
        "ru": "🧠 <b>Модель открыта: {model}</b>\nОплата разовая. Каждый ответ стоит {cost} с внутреннего баланса.\nВыбрать модель — /model. Поддержка — /paysupport.",
        "uk": "🧠 <b>Модель відкрито: {model}</b>\nОплата разова. Кожна відповідь коштує {cost} із внутрішнього балансу.\nОбрати модель — /model. Підтримка — /paysupport.",
        "be": "🧠 <b>Мадэль адкрыта: {model}</b>\nАплата разавая. Кожны адказ каштуе {cost} з унутранага балансу.\nВыбраць мадэль — /model. Падтрымка — /paysupport.",
        "en": "🧠 <b>Model unlocked: {model}</b>\nOne-time payment. Each answer costs {cost} from your app balance.\nChoose a model: /model. Support: /paysupport.",
    },
    "pay.model_already": {
        "ru": "✅ Этот платёж уже учтён. Доступные модели — /model. Вопросы по доступу или возврату — /paysupport.",
        "uk": "✅ Цей платіж уже враховано. Доступні моделі — /model. Питання щодо доступу або повернення — /paysupport.",
        "be": "✅ Гэты плацёж ужо ўлічаны. Даступныя мадэлі — /model. Пытанні пра доступ або вяртанне — /paysupport.",
        "en": "✅ This payment was already recorded. Available models: /model. Access or refund questions: /paysupport.",
    },
    "pay.paid": {
        "ru": "✅ <b>Оплата получена!</b>\nНачислено: <b>+{amount}</b>\nБаланс: <b>{balance}</b>\n\nВнутренние кредиты не сгорают, вывести их в деньги нельзя. Поддержка — /paysupport.",
        "uk": "✅ <b>Оплату отримано!</b>\nНараховано: <b>+{amount}</b>\nБаланс: <b>{balance}</b>\n\nВнутрішні кредити не згорають, вивести їх у гроші не можна. Підтримка — /paysupport.",
        "be": "✅ <b>Аплата атрымана!</b>\nНалічана: <b>+{amount}</b>\nБаланс: <b>{balance}</b>\n\nУнутраныя крэдыты не згараюць, вывесці іх у грошы нельга. Падтрымка — /paysupport.",
        "en": "✅ <b>Payment received!</b>\nAdded: <b>+{amount}</b>\nBalance: <b>{balance}</b>\n\nApp credit never expires and cannot be withdrawn as cash. Support: /paysupport.",
    },
    "pay.already": {
        "ru": "✅ Эта оплата уже учтена. Баланс: <b>{balance}</b>.",
        "uk": "✅ Цю оплату вже враховано. Баланс: <b>{balance}</b>.",
        "be": "✅ Гэтая аплата ўжо ўлічана. Баланс: <b>{balance}</b>.",
        "en": "✅ This payment was already credited. Balance: <b>{balance}</b>.",
    },
    # ------------------------------------------------------------------ общее
    "sub.required": {
        "ru": "🔒 Чтобы пользоваться ботом, сначала подпишись на канал {channel}.",
        "uk": "🔒 Щоб користуватися ботом, спочатку підпишись на канал {channel}.",
        "be": "🔒 Каб карыстацца ботам, спачатку падпішыся на канал {channel}.",
        "en": "🔒 Subscribe to the channel {channel} to use the bot.",
    },
    "sub.disabled": {
        "ru": "Проверка подписки сейчас выключена.",
        "uk": "Перевірка підписки зараз вимкнена.",
        "be": "Праверка падпіскі зараз выключана.",
        "en": "The subscription check is disabled right now.",
    },
    "sub.join": {
        "ru": "📢 Подписаться",
        "uk": "📢 Підписатися",
        "be": "📢 Падпісацца",
        "en": "📢 Subscribe",
    },
    "sub.check": {
        "ru": "✅ Проверить подписку",
        "uk": "✅ Перевірити підписку",
        "be": "✅ Праверыць падпіску",
        "en": "✅ Check subscription",
    },
    "sub.unavailable": {
        "ru": "Сейчас Telegram не дал проверить подписку. Попробуй ещё раз позже. Если это повторяется, сообщи администратору канала.",
        "uk": "Зараз Telegram не дозволив перевірити підписку. Спробуй ще раз пізніше. Якщо це повторюється, повідом адміністратора каналу.",
        "be": "Зараз Telegram не дазволіў праверыць падпіску. Паспрабуй яшчэ раз пазней. Калі гэта паўтараецца, паведамі адміністратару канала.",
        "en": "Telegram couldn't verify your subscription right now. Try again later, or contact the channel administrator if this continues.",
    },
    "sub.not_yet": {
        "ru": "Подписка пока не найдена. Подпишись и нажми «Проверить подписку».",
        "uk": "Підписку ще не знайдено. Підпишись і натисни «Перевірити підписку».",
        "be": "Падпіска пакуль не знойдзена. Падпішыся і націсні «Праверыць падпіску».",
        "en": "Subscription not found yet. Subscribe, then tap “Check subscription”.",
    },
    "sub.ok": {
        "ru": "Подписка подтверждена! ✅",
        "uk": "Підписку підтверджено! ✅",
        "be": "Падпіску пацверджана! ✅",
        "en": "Subscription verified! ✅",
    },
    # ------------------------------------------------------- гейт в группах
    "gate.group": {
        "ru": "🔒 {name}, чтобы писать в этом чате, подпишись на канал {channel}. После подписки просто отправь сообщение ещё раз.",
        "uk": "🔒 {name}, щоб писати в цьому чаті, підпишись на канал {channel}. Після підписки просто надішли повідомлення ще раз.",
        "be": "🔒 {name}, каб пісаць у гэтым чаце, падпішыся на канал {channel}. Пасля падпіскі проста дашлі паведамленне яшчэ раз.",
        "en": "🔒 {name}, subscribe to {channel} to write in this chat. After subscribing, just send your message again.",
    },
    # ------------------------------------------------------------- розыгрыши
    "give.post": {
        "ru": "🎉 <b>Розыгрыш!</b>\n\n🎁 Приз: <b>{prize}</b>\n👥 Победителей: <b>{winners}</b>\n⏰ До: <b>{until}</b>\n{condition}\n\nЖми кнопку ниже — участвовать можно один раз.",
        "uk": "🎉 <b>Розиграш!</b>\n\n🎁 Приз: <b>{prize}</b>\n👥 Переможців: <b>{winners}</b>\n⏰ До: <b>{until}</b>\n{condition}\n\nТисни кнопку нижче — брати участь можна один раз.",
        "be": "🎉 <b>Розыгрыш!</b>\n\n🎁 Прыз: <b>{prize}</b>\n👥 Пераможцаў: <b>{winners}</b>\n⏰ Да: <b>{until}</b>\n{condition}\n\nЦісні кнопку ніжэй — удзельнічаць можна адзін раз.",
        "en": "🎉 <b>Giveaway!</b>\n\n🎁 Prize: <b>{prize}</b>\n👥 Winners: <b>{winners}</b>\n⏰ Until: <b>{until}</b>\n{condition}\n\nTap the button below — one entry per person.",
    },
    "give.condition_sub": {
        "ru": "🔒 Нужна подписка на {channel}.",
        "uk": "🔒 Потрібна підписка на {channel}.",
        "be": "🔒 Патрэбна падпіска на {channel}.",
        "en": "🔒 Subscription to {channel} is required.",
    },
    "give.condition_free": {
        "ru": "✅ Подписка не обязательна.",
        "uk": "✅ Підписка не обов'язкова.",
        "be": "✅ Падпіска не абавязковая.",
        "en": "✅ No subscription required.",
    },
    "give.join_btn": {
        "ru": "🎉 Участвовать",
        "uk": "🎉 Брати участь",
        "be": "🎉 Удзельнічаць",
        "en": "🎉 Join",
    },
    "give.joined": {
        "ru": "✅ Ты в списке! Участников: {n}.",
        "uk": "✅ Ти в списку! Учасників: {n}.",
        "be": "✅ Ты ў спісе! Удзельнікаў: {n}.",
        "en": "✅ You're in! Participants: {n}.",
    },
    "give.already": {
        "ru": "Ты уже участвуешь в этом розыгрыше.",
        "uk": "Ти вже береш участь у цьому розиграші.",
        "be": "Ты ўжо ўдзельнічаеш у гэтым розыгрышы.",
        "en": "You're already participating in this giveaway.",
    },
    "give.over": {
        "ru": "Этот розыгрыш уже завершён.",
        "uk": "Цей розиграш уже завершено.",
        "be": "Гэты розыгрыш ужо завершаны.",
        "en": "This giveaway is already over.",
    },
    "give.need_sub": {
        "ru": "🔒 Сначала подпишись на канал {channel}, потом жми «Участвовать».",
        "uk": "🔒 Спочатку підпишись на канал {channel}, потім тисни «Брати участь».",
        "be": "🔒 Спачатку падпішыся на канал {channel}, потым цісні «Удзельнічаць».",
        "en": "🔒 Subscribe to {channel} first, then tap “Join”.",
    },
    "give.result": {
        "ru": "🏆 <b>Розыгрыш завершён</b>\n\n🎁 Приз: <b>{prize}</b>\n👥 Участников: <b>{n}</b>\n\n🏅 Победители:\n{winners}",
        "uk": "🏆 <b>Розиграш завершено</b>\n\n🎁 Приз: <b>{prize}</b>\n👥 Учасників: <b>{n}</b>\n\n🏅 Переможці:\n{winners}",
        "be": "🏆 <b>Розыгрыш завершаны</b>\n\n🎁 Прыз: <b>{prize}</b>\n👥 Удзельнікаў: <b>{n}</b>\n\n🏅 Пераможцы:\n{winners}",
        "en": "🏆 <b>Giveaway finished</b>\n\n🎁 Prize: <b>{prize}</b>\n👥 Participants: <b>{n}</b>\n\n🏅 Winners:\n{winners}",
    },
    "give.no_entries": {
        "ru": "🏆 <b>Розыгрыш завершён</b>\n\n🎁 Приз: <b>{prize}</b>\n\nУчастников не было — победителей нет.",
        "uk": "🏆 <b>Розиграш завершено</b>\n\n🎁 Приз: <b>{prize}</b>\n\nУчасників не було — переможців немає.",
        "be": "🏆 <b>Розыгрыш завершаны</b>\n\n🎁 Прыз: <b>{prize}</b>\n\nУдзельнікаў не было — пераможцаў няма.",
        "en": "🏆 <b>Giveaway finished</b>\n\n🎁 Prize: <b>{prize}</b>\n\nNobody joined — no winners.",
    },
    "give.win_dm": {
        "ru": "🏆 Поздравляем! Ты победил в розыгрыше.\n\n🎁 Приз: <b>{prize}</b>\n\nНапиши администратору чата, чтобы получить приз.",
        "uk": "🏆 Вітаємо! Ти переміг у розиграші.\n\n🎁 Приз: <b>{prize}</b>\n\nНапиши адміністратору чату, щоб отримати приз.",
        "be": "🏆 Віншуем! Ты перамог у розыгрышы.\n\n🎁 Прыз: <b>{prize}</b>\n\nНапішы адміністратару чата, каб атрымаць прыз.",
        "en": "🏆 Congratulations! You won the giveaway.\n\n🎁 Prize: <b>{prize}</b>\n\nMessage the chat admin to claim it.",
    },
    "give.finished_short": {
        "ru": "🏆 Розыгрыш «{prize}» завершён.",
        "uk": "🏆 Розиграш «{prize}» завершено.",
        "be": "🏆 Розыгрыш «{prize}» завершаны.",
        "en": "🏆 The “{prize}” giveaway has finished.",
    },
    "give.ask_prize": {
        "ru": "🎁 <b>Новый розыгрыш</b>\n\nЧто разыгрываем? Пришли приз одним сообщением (2–120 символов).",
        "uk": "🎁 <b>Новий розиграш</b>\n\nЩо розігруємо? Надішли приз одним повідомленням (2–120 символів).",
        "be": "🎁 <b>Новы розыгрыш</b>\n\nШто разыгрываем? Дашлі прыз адным паведамленнем (2–120 сімвалаў).",
        "en": "🎁 <b>New giveaway</b>\n\nWhat are we giving away? Send the prize in one message (2–120 characters).",
    },
    "give.ask_winners": {
        "ru": "👥 Сколько победителей?",
        "uk": "👥 Скільки переможців?",
        "be": "👥 Колькі пераможцаў?",
        "en": "👥 How many winners?",
    },
    "give.ask_duration": {
        "ru": "⏰ Сколько времени на участие?",
        "uk": "⏰ Скільки часу на участь?",
        "be": "⏰ Колькі часу на ўдзел?",
        "en": "⏰ How long should it run?",
    },
    "give.ask_sub": {
        "ru": "🔒 Пускать только подписчиков канала?",
        "uk": "🔒 Пускати лише підписників каналу?",
        "be": "🔒 Пускаць толькі падпісчыкаў канала?",
        "en": "🔒 Require a channel subscription?",
    },
    "give.yes": {
        "ru": "✅ Да", "uk": "✅ Так", "be": "✅ Так", "en": "✅ Yes",
    },
    "give.no": {
        "ru": "Нет", "uk": "Ні", "be": "Не", "en": "No",
    },
    "give.cancel": {
        "ru": "❌ Отмена", "uk": "❌ Скасувати", "be": "❌ Адмена", "en": "❌ Cancel",
    },
    "give.cancelled": {
        "ru": "Розыгрыш отменён.",
        "uk": "Розиграш скасовано.",
        "be": "Розыгрыш адменены.",
        "en": "Giveaway cancelled.",
    },
    "give.created": {
        "ru": "✅ Розыгрыш создан! Он уже появился в чате.",
        "uk": "✅ Розиграш створено! Він уже з'явився в чаті.",
        "be": "✅ Розыгрыш створаны! Ён ужо з'явіўся ў чаце.",
        "en": "✅ Giveaway created! It's already posted in the chat.",
    },
    "give.no_rights": {
        "ru": "Только админ чата или сотрудник бота может делать розыгрыши.",
        "uk": "Лише адмін чату або співробітник бота може робити розиграші.",
        "be": "Толькі адмін чата або супрацоўнік бота можа рабіць розыгрышы.",
        "en": "Only a chat admin or bot staff can run giveaways.",
    },
    "give.bad_prize": {
        "ru": "Приз — от 2 до 120 символов, без переносов строк.",
        "uk": "Приз — від 2 до 120 символів, без перенесень рядків.",
        "be": "Прыз — ад 2 да 120 сімвалаў, без пераносаў радкоў.",
        "en": "The prize must be 2–120 characters, without line breaks.",
    },
    "give.private_hint": {
        "ru": "Создать розыгрыш можно в группе: отправь там <code>/giveaway</code>. Здесь — список и управление.",
        "uk": "Створити розиграш можна в групі: надішли там <code>/giveaway</code>. Тут — список і керування.",
        "be": "Стварыць розыгрыш можна ў групе: дашлі там <code>/giveaway</code>. Тут — спіс і кіраванне.",
        "en": "Create a giveaway in a group: send <code>/giveaway</code> there. Here you can list and manage them.",
    },
    "give.admin_empty": {
        "ru": "Активных розыгрышей нет.",
        "uk": "Активних розиграшів немає.",
        "be": "Актыўных розыгрышаў няма.",
        "en": "No active giveaways.",
    },
    "give.admin_list": {
        "ru": "🎁 <b>Розыгрыши</b>\n\nАктивных: <b>{active}</b> · завершено: {finished}\n\n",
        "uk": "🎁 <b>Розиграші</b>\n\nАктивних: <b>{active}</b> · завершено: {finished}\n\n",
        "be": "🎁 <b>Розыгрышы</b>\n\nАктыўных: <b>{active}</b> · завершана: {finished}\n\n",
        "en": "🎁 <b>Giveaways</b>\n\nActive: <b>{active}</b> · finished: {finished}\n\n",
    },
    "give.admin_line": {
        "ru": "• #{id} · {prize} · участников {n} · до {until}",
        "uk": "• #{id} · {prize} · учасників {n} · до {until}",
        "be": "• #{id} · {prize} · удзельнікаў {n} · да {until}",
        "en": "• #{id} · {prize} · participants {n} · until {until}",
    },
    "give.finish_btn": {
        "ru": "🏁 Завершить", "uk": "🏁 Завершити", "be": "🏁 Завяршыць", "en": "🏁 Finish",
    },
    "give.cancel_btn": {
        "ru": "❌ Отменить", "uk": "❌ Скасувати", "be": "❌ Адмяніць", "en": "❌ Cancel",
    },
    "give.not_found": {
        "ru": "Розыгрыш не найден.",
        "uk": "Розиграш не знайдено.",
        "be": "Розыгрыш не знойдзены.",
        "en": "Giveaway not found.",
    },
    "lang.pick": {
        "ru": "🌍 <b>Выбери язык общения</b>\n\nНа нём будет интерфейс. Ответы на задания бот даёт на языке самого задания.",
        "uk": "🌍 <b>Обери мову спілкування</b>\n\nНею буде інтерфейс. Відповіді на завдання бот дає мовою самого завдання.",
        "be": "🌍 <b>Абяры мову зносін</b>\n\nНа ёй будзе інтэрфейс. Адказы на заданні бот дае мовай самога задання.",
        "en": "🌍 <b>Choose your language</b>\n\nThe interface will use it. Task answers follow the language of the task itself.",
    },
    "lang.saved": {
        "ru": "✅ Язык сохранён: {name}",
        "uk": "✅ Мову збережено: {name}",
        "be": "✅ Мова захавана: {name}",
        "en": "✅ Language saved: {name}",
    },
    "lang.current": {
        "ru": "🌍 Текущий язык: <b>{name}</b>",
        "uk": "🌍 Поточна мова: <b>{name}</b>",
        "be": "🌍 Бягучая мова: <b>{name}</b>",
        "en": "🌍 Current language: <b>{name}</b>",
    },
    "btn.lang": {"ru": "🌍 Язык", "uk": "🌍 Мова", "be": "🌍 Мова", "en": "🌍 Language"},
    "menu.model": {"ru": "🧠 Модель", "uk": "🧠 Модель", "be": "🧠 Мадэль", "en": "🧠 Model"},
    "menu.styles": {
        "ru": "🎨 Стили",
        "uk": "🎨 Стилі",
        "be": "🎨 Стылі",
        "en": "🎨 Styles",
    },
    "styles.title": {
        "ru": "🎨 <b>Стили ответов</b>",
        "uk": "🎨 <b>Стилі відповідей</b>",
        "be": "🎨 <b>Стылі адказаў</b>",
        "en": "🎨 <b>Answer styles</b>",
    },
    "styles.current": {
        "ru": "Текущий: <b>{value}</b>",
        "uk": "Поточний: <b>{value}</b>",
        "be": "Бягучы: <b>{value}</b>",
        "en": "Current: <b>{value}</b>",
    },
    "styles.auto": {
        "ru": "🌐 Универсальный",
        "uk": "🌐 Універсальний",
        "be": "🌐 Універсальны",
        "en": "🌐 Universal",
    },
    "styles.study": {
        "ru": "🎓 Учебный",
        "uk": "🎓 Навчальний",
        "be": "🎓 Навучальны",
        "en": "🎓 Study",
    },
    "styles.code": {
        "ru": "💻 Кодерский",
        "uk": "💻 Кодерський",
        "be": "💻 Кодэрскі",
        "en": "💻 Code",
    },
    "styles.auto.desc": {
        "ru": "сильный эксперт во всех темах: учёба, код, работа, тексты, анализ.",
        "uk": "сильний експерт у всіх темах: навчання, код, робота, тексти, аналіз.",
        "be": "моцны эксперт ва ўсіх тэмах: навучанне, код, праца, тэксты, аналіз.",
        "en": "a strong expert in every topic: study, code, work, texts, analysis.",
    },
    "styles.expert": {
        "ru": "🚀 Максимум",
        "uk": "🚀 Максимум",
        "be": "🚀 Максімум",
        "en": "🚀 Maximum",
    },
    "styles.expert.desc": {
        "ru": "максимальная глубина: краевые случаи, варианты с плюсами и минусами, следующий шаг.",
        "uk": "максимальна глибина: крайові випадки, варіанти з плюсами й мінусами, наступний крок.",
        "be": "максімальная глыбіня: крайнія выпадкі, варыянты з плюсамі і мінусамі, наступны крок.",
        "en": "maximum depth: edge cases, options with pros and cons, next step.",
    },
    "styles.study.desc": {
        "ru": "репетитор: объясняет по шагам, разбирает ошибки и готовит к контрольным.",
        "uk": "репетитор: пояснює покроково, розбирає помилки й готує до контрольних.",
        "be": "рэпетытар: тлумачыць па кроках, разбірае памылкі і рыхтуе да кантрольных.",
        "en": "tutor: explains step by step, breaks down mistakes and prepares for tests.",
    },
    "styles.code.desc": {
        "ru": "senior-разработчик: полный код HTML/CSS/JS и Python, готовые файлы.",
        "uk": "senior-розробник: повний код HTML/CSS/JS і Python, готові файли.",
        "be": "senior-распрацоўшчык: поўны код HTML/CSS/JS і Python, гатовыя файлы.",
        "en": "senior developer: full HTML/CSS/JS and Python code, ready-made files.",
    },
    "styles.hint": {
        "ru": "Стиль влияет на все ответы. Предмет бот по-прежнему определяет сам.",
        "uk": "Стиль впливає на всі відповіді. Предмет бот і далі визначає сам.",
        "be": "Стыль уплывае на ўсе адказы. Прадмет бот па-ранейшаму вызначае сам.",
        "en": "The style affects every answer. The bot still detects the subject itself.",
    },
    "styles.saved": {
        "ru": "Стиль включён: {value}",
        "uk": "Стиль увімкнено: {value}",
        "be": "Стыль уключаны: {value}",
        "en": "Style enabled: {value}",
    },
    "menu.buy": {
        "ru": "💵 Пополнить баланс",
        "uk": "💵 Поповнити баланс",
        "be": "💵 Папоўніць баланс",
        "en": "💵 Top up balance",
    },
    "menu.support": {
        "ru": "🆘 Поддержка",
        "uk": "🆘 Підтримка",
        "be": "🆘 Падтрымка",
        "en": "🆘 Support",
    },
    "menu.donate": {
        "ru": "💎 Поддержать автора",
        "uk": "💎 Підтримати автора",
        "be": "💎 Падтрымаць аўтара",
        "en": "💎 Support the author",
    },
    "donate.text": {
        "ru": (
            "💎 <b>Поддержать автора</b>\n\n"
            "Спасибо, что пользуешься ботом! Можно отправить любую сумму "
            "в токене <b>GRAM</b> (сеть TON) на кошелёк:\n\n"
            "<code>{wallet}</code>\n\n"
            "Важно: в кошельке выбери именно токен GRAM, а не TON. "
            "Донат не пополняет внутренний баланс — это благодарность автору."
        ),
        "uk": (
            "💎 <b>Підтримати автора</b>\n\n"
            "Дякую, що користуєшся ботом! Можна надіслати будь-яку суму "
            "в токені <b>GRAM</b> (мережа TON) на гаманець:\n\n"
            "<code>{wallet}</code>\n\n"
            "Важливо: у гаманці вибери саме токен GRAM, а не TON. "
            "Донат не поповнює внутрішній баланс — це подяка автору."
        ),
        "be": (
            "💎 <b>Падтрымаць аўтара</b>\n\n"
            "Дзякуй, што карыстаешся ботам! Можна адправіць любую суму "
            "ў токене <b>GRAM</b> (сетка TON) на кашалёк:\n\n"
            "<code>{wallet}</code>\n\n"
            "Важна: у кашальку выберы менавіта токен GRAM, а не TON. "
            "Донат не папаўняе ўнутраны баланс — гэта падзяка аўтару."
        ),
        "en": (
            "💎 <b>Support the author</b>\n\n"
            "Thanks for using the bot! You can send any amount "
            "in the <b>GRAM</b> token (TON network) to the wallet:\n\n"
            "<code>{wallet}</code>\n\n"
            "Important: in your wallet pick the GRAM token, not TON. "
            "Donations do not top up your app balance; they support the author."
        ),
    },
    "donate.open": {
        "ru": "💎 Открыть в приложении",
        "uk": "💎 Відкрити в застосунку",
        "be": "💎 Адкрыць у праграме",
        "en": "💎 Open in the app",
    },
    "menu.files": {
        "ru": "📎 Файлы",
        "uk": "📎 Файли",
        "be": "📎 Файлы",
        "en": "📎 Files",
    },
    "menu.leaks": {
        "ru": "🗂 Сливы",
        "uk": "🗂 Зливи",
        "be": "🗂 Злівы",
        "en": "🗂 Leaks",
    },
    "leaks.title": {
        "ru": "🗂 Сливы\n\nФайлы от админов. Выбери файл — пришлю документ с комментарием.",
        "uk": "🗂 Зливи\n\nФайли від адмінів. Обери файл — надішлю документ із коментарем.",
        "be": "🗂 Злівы\n\nФайлы ад адмінаў. Выберы файл — дашлю дакумент з каментаром.",
        "en": "🗂 Leaks\n\nFiles from admins. Pick one — I'll send the document with its comment.",
    },
    "leaks.empty": {
        "ru": "Пока ничего не выложили. Заглядывай позже.",
        "uk": "Поки нічого не виклали. Зазирни пізніше.",
        "be": "Пакуль нічого не выклалі. Заглянь пазней.",
        "en": "Nothing posted yet. Check back later.",
    },
    "leaks.gone": {
        "ru": "Файл уже удалён.",
        "uk": "Файл уже видалено.",
        "be": "Файл ужо выдалены.",
        "en": "This file was deleted.",
    },
    "leaks.sent": {
        "ru": "Отправляю файл…",
        "uk": "Надсилаю файл…",
        "be": "Дасылаю файл…",
        "en": "Sending the file…",
    },
    "leaks.share": {
        "ru": "🔗 Поделиться",
        "uk": "🔗 Поділитися",
        "be": "🔗 Падзяліцца",
        "en": "🔗 Share",
    },
    "leaks.private": {
        "ru": "Сливы доступны в личке с ботом: @{username}",
        "uk": "Зливи доступні в особистих із ботом: @{username}",
        "be": "Злівы даступныя ў асабістых з ботам: @{username}",
        "en": "Leaks are available in the bot DM: @{username}",
    },
    "inline.answer_title": {
        "ru": "💬 {prompt}",
        "uk": "💬 {prompt}",
        "be": "💬 {prompt}",
        "en": "💬 {prompt}",
    },
    "inline.answer_desc": {
        "ru": "Ответ ИИ — отправить в этот чат",
        "uk": "Відповідь ШІ — надіслати в цей чат",
        "be": "Адказ ШІ — даслаць у гэты чат",
        "en": "AI answer — send to this chat",
    },
    "inline.share_title": {
        "ru": "✂️ Короткая версия",
        "uk": "✂️ Коротка версія",
        "be": "✂️ Кароткая версія",
        "en": "✂️ Short version",
    },
    "inline.share_desc": {
        "ru": "Только начало ответа, без простыни",
        "uk": "Лише початок відповіді, без простирадла",
        "be": "Толькі пачатак адказу, без прасціны",
        "en": "Just the beginning, no wall of text",
    },
    "inline.open": {
        "ru": "Открыть чат с ботом",
        "uk": "Відкрити чат із ботом",
        "be": "Адкрыць чат з ботам",
        "en": "Open the bot chat",
    },
    "inline.limit_title": {
        "ru": "💵 Недостаточно баланса",
        "uk": "💵 Недостатньо балансу",
        "be": "💵 Недастаткова балансу",
        "en": "💵 Insufficient balance",
    },
    "inline.limit_text": {
        "ru": "На балансе не хватает $0.01 для ответа ИИ. Открой бота: /bonus или /buy.",
        "uk": "На балансі бракує $0.01 для відповіді ШІ. Відкрий бота: /bonus або /buy.",
        "be": "На балансе не хапае $0.01 для адказу ШІ. Адкрый бота: /bonus або /buy.",
        "en": "You need $0.01 in app credit for an AI answer. Open the bot: /bonus or /buy.",
    },
    "inline.limit_desc": {
        "ru": "Нажми «Открыть чат» ниже",
        "uk": "Натисни «Відкрити чат» нижче",
        "be": "Націсні «Адкрыць чат» ніжэй",
        "en": "Tap “Open the bot chat” below",
    },
    "inline.slow_title": {
        "ru": "⏳ Не успел за 10 секунд",
        "uk": "⏳ Не встиг за 10 секунд",
        "be": "⏳ Не паспеў за 10 секунд",
        "en": "⏳ Took longer than 10 seconds",
    },
    "inline.slow_text": {
        "ru": "Inline-режим торопится: у Telegram лимит на ответ. Открой бота — там подожду сколько нужно.",
        "uk": "Inline-режим поспішає: у Telegram ліміт на відповідь. Відкрий бота — там зачекаю скільки треба.",
        "be": "Inline-рэжым спяшаецца: у Telegram ліміт на адказ. Адкрый бота — там пачакаю колькі трэба.",
        "en": "Inline mode is in a hurry: Telegram caps response time. Open the bot and I'll wait as long as needed.",
    },
    "inline.slow_desc": {
        "ru": "Задай вопрос в чате с ботом",
        "uk": "Задай питання в чаті з ботом",
        "be": "Задай пытанне ў чаце з ботам",
        "en": "Ask in the bot chat",
    },
    "inline.error_title": {
        "ru": "⚠️ Не получилось",
        "uk": "⚠️ Не вийшло",
        "be": "⚠️ Не атрымалася",
        "en": "⚠️ Something went wrong",
    },
    "inline.error_text": {
        "ru": "Модель не ответила. Открой бота и попробуй ещё раз.",
        "uk": "Модель не відповіла. Відкрий бота й спробуй ще раз.",
        "be": "Мадэль не адказала. Адкрый бота і паспрабуй яшчэ раз.",
        "en": "The model didn't answer. Open the bot and try again.",
    },
    "inline.error_desc": {
        "ru": "Повторить в чате с ботом",
        "uk": "Повторити в чаті з ботом",
        "be": "Паўтарыць у чаце з ботам",
        "en": "Retry in the bot chat",
    },
    "menu.lang": {"ru": "🌍 Язык", "uk": "🌍 Мова", "be": "🌍 Мова", "en": "🌍 Language"},
    "menu.help": {"ru": "❓ Справка", "uk": "❓ Довідка", "be": "❓ Даведка", "en": "❓ Help"},
    "menu.check": {
        "ru": "✅ Проверка",
        "uk": "✅ Перевірка",
        "be": "✅ Праверка",
        "en": "✅ Check",
    },
    "menu.imagine": {
        "ru": "🖌 Картинка",
        "uk": "🖌 Картинка",
        "be": "🖌 Малюнак",
        "en": "🖌 Image",
    },
    "menu.tickets": {
        "ru": "🎫 Обращения",
        "uk": "🎫 Звернення",
        "be": "🎫 Звароты",
        "en": "🎫 Tickets",
    },
    "menu.reset": {
        "ru": "🧹 Сброс",
        "uk": "🧹 Скинути",
        "be": "🧹 Скінуць",
        "en": "🧹 Reset",
    },
    "menu.terms": {
        "ru": "📄 Условия",
        "uk": "📄 Умови",
        "be": "📄 Умовы",
        "en": "📄 Terms",
    },
    "menu.admin": {
        "ru": "⚙️ Админка",
        "uk": "⚙️ Адмінка",
        "be": "⚙️ Адмінка",
        "en": "⚙️ Admin",
    },
    "menu.bonus": {
        "ru": "🎁 Бонус дня",
        "uk": "🎁 Бонус дня",
        "be": "🎁 Бонус дня",
        "en": "🎁 Daily bonus",
    },
    "menu.promo": {
        "ru": "🎟 Промокод",
        "uk": "🎟 Промокод",
        "be": "🎟 Промокод",
        "en": "🎟 Promo code",
    },
    "menu.invite": {
        "ru": "👥 Пригласить друга",
        "uk": "👥 Запросити друга",
        "be": "👥 Запрасіць сябра",
        "en": "👥 Invite a friend",
    },
    "bonus.ok": {
        "ru": (
            "🎁 <b>Бонус получен: +{amount}</b>\n"
            "Серия: <b>{streak}</b> дн. подряд.\n"
            "Баланс: <b>{balance}</b>\n\n"
            "<i>Заходи каждый день — бонус растёт до {top}.</i>"
        ),
        "uk": (
            "🎁 <b>Бонус отримано: +{amount}</b>\n"
            "Серія: <b>{streak}</b> дн. підряд.\n"
            "Баланс: <b>{balance}</b>\n\n"
            "<i>Заходь щодня — бонус зростає до {top}.</i>"
        ),
        "be": (
            "🎁 <b>Бонус атрыманы: +{amount}</b>\n"
            "Серыя: <b>{streak}</b> дз. запар.\n"
            "Баланс: <b>{balance}</b>\n\n"
            "<i>Заходзь штодня — бонус расце да {top}.</i>"
        ),
        "en": (
            "🎁 <b>Bonus claimed: +{amount}</b>\n"
            "Streak: <b>{streak}</b> day(s) in a row.\n"
            "Balance: <b>{balance}</b>\n\n"
            "<i>Come back every day — the bonus grows up to {top}.</i>"
        ),
    },
    "bonus.already": {
        "ru": (
            "🎁 Бонус дня уже получен.\n"
            "Серия: <b>{streak}</b> дн. · баланс: <b>{balance}</b>\n\n"
            "<i>Следующий бонус — завтра.</i>"
        ),
        "uk": (
            "🎁 Бонус дня вже отримано.\n"
            "Серія: <b>{streak}</b> дн. · баланс: <b>{balance}</b>\n\n"
            "<i>Наступний бонус — завтра.</i>"
        ),
        "be": (
            "🎁 Бонус дня ўжо атрыманы.\n"
            "Серыя: <b>{streak}</b> дз. · баланс: <b>{balance}</b>\n\n"
            "<i>Наступны бонус — заўтра.</i>"
        ),
        "en": (
            "🎁 Today's bonus is already claimed.\n"
            "Streak: <b>{streak}</b> day(s) · balance: <b>{balance}</b>\n\n"
            "<i>Next bonus tomorrow.</i>"
        ),
    },
    "bonus.ok_short": {
        "ru": "🎁 +{amount} на баланс",
        "uk": "🎁 +{amount} на баланс",
        "be": "🎁 +{amount} на баланс",
        "en": "🎁 +{amount} app credit",
    },
    "bonus.already_short": {
        "ru": "Уже получен сегодня",
        "uk": "Уже отримано сьогодні",
        "be": "Ужо атрыманы сёння",
        "en": "Already claimed today",
    },
    "bonus.private": {
        "ru": "🎁 Бонус дня выдаётся в личке. Напиши мне: @{username}",
        "uk": "🎁 Бонус дня видається в особистих. Напиши мені: @{username}",
        "be": "🎁 Бонус дня выдаецца ў асабістых. Напішы мне: @{username}",
        "en": "🎁 The daily bonus is given in private. Message me: @{username}",
    },
    # ------------------------------------------------------------- геймификация
    "xp.level_up": {
        "ru": "⬆️ Новый уровень {level} — {rank}!",
        "uk": "⬆️ Новий рівень {level} — {rank}!",
        "be": "⬆️ Новы ўзровень {level} — {rank}!",
        "en": "⬆️ Level up: {level} — {rank}!",
    },
    "xp.achievement": {
        "ru": "🏆 Достижение: {icon} {title}",
        "uk": "🏆 Досягнення: {icon} {title}",
        "be": "🏆 Дасягненне: {icon} {title}",
        "en": "🏆 Achievement: {icon} {title}",
    },
    "bonus.freeze": {
        "ru": "❄️ Заморозка сохранила серию — пропуск дня не сбросил счёт.",
        "uk": "❄️ Заморозка зберегла серію — пропуск дня не скинув лік.",
        "be": "❄️ Замарожванне захавала серыю — пропуск дня не скінуў лік.",
        "en": "❄️ A streak freeze saved your streak after a missed day.",
    },
    "me.xp_line": {
        "ru": "🏅 Уровень {level} · {rank} · <b>{xp}</b> XP · сезон #{season_rank} · ❄️ {freezes}\n",
        "uk": "🏅 Рівень {level} · {rank} · <b>{xp}</b> XP · сезон #{season_rank} · ❄️ {freezes}\n",
        "be": "🏅 Узровень {level} · {rank} · <b>{xp}</b> XP · сезон #{season_rank} · ❄️ {freezes}\n",
        "en": "🏅 Level {level} · {rank} · <b>{xp}</b> XP · season #{season_rank} · ❄️ {freezes}\n",
    },
    "season.title": {
        "ru": "🏆 Сезон {season}",
        "uk": "🏆 Сезон {season}",
        "be": "🏆 Сезон {season}",
        "en": "🏆 Season {season}",
    },
    "season.rank": {
        "ru": "Твоё место: <b>#{rank}</b> · <b>{xp}</b> XP за сезон",
        "uk": "Твоє місце: <b>#{rank}</b> · <b>{xp}</b> XP за сезон",
        "be": "Тваё месца: <b>#{rank}</b> · <b>{xp}</b> XP за сезон",
        "en": "Your place: <b>#{rank}</b> · <b>{xp}</b> XP this season",
    },
    "season.empty": {
        "ru": "В этом сезоне пока пусто. Задай вопрос — и стань первым в топе!",
        "uk": "У цьому сезоні поки порожньо. Постав питання — і стань першим у топі!",
        "be": "У гэтым сезоне пакуль пуста. Задай пытанне — і стань першым у топе!",
        "en": "This season is empty so far. Ask a question and take the top spot!",
    },
    "season.line": {
        "ru": "{n}. <b>{name}</b> — {xp} XP",
        "uk": "{n}. <b>{name}</b> — {xp} XP",
        "be": "{n}. <b>{name}</b> — {xp} XP",
        "en": "{n}. <b>{name}</b> — {xp} XP",
    },
    "season.me_mark": {
        "ru": " ← ты",
        "uk": " ← ти",
        "be": " ← ты",
        "en": " ← you",
    },
    "season.footer": {
        "ru": "\n<i>Сезон — календарный месяц. XP дают ответы, бонусы, приглашения, картинки и голосовые.</i>",
        "uk": "\n<i>Сезон — календарний місяць. XP дають відповіді, бонуси, запрошення, картинки й голосові.</i>",
        "be": "\n<i>Сезон — каляндарны месяц. XP даюць адказы, бонусы, запрашэнні, малюнкі і галасавыя.</i>",
        "en": "\n<i>A season is a calendar month. XP comes from answers, bonuses, invites, images and voice.</i>",
    },
    "season.private": {
        "ru": "🏆 Сезонный топ доступен в личке: @{username}",
        "uk": "🏆 Сезонний топ доступний в особистих: @{username}",
        "be": "🏆 Сезонны топ даступны ў асабістых: @{username}",
        "en": "🏆 The season leaderboard is available in private: @{username}",
    },
    # ---------------------------------------------------------------- голос
    "voice.listening": {
        "ru": "🎙 Слушаю и расшифровываю…",
        "uk": "🎙 Слухаю і розшифровую…",
        "be": "🎙 Слухаю і расшыфроўваю…",
        "en": "🎙 Listening and transcribing…",
    },
    "voice.on": {
        "ru": "🔊 Автоозвучка включена: ответы будут приходить текстом и голосом.\nОтключить — /voice.",
        "uk": "🔊 Автоозвучка увімкнена: відповіді приходитимуть текстом і голосом.\nВимкнути — /voice.",
        "be": "🔊 Аўтаагучванне ўключана: адказы будуць прыходзіць тэкстам і голасам.\nВыключыць — /voice.",
        "en": "🔊 Auto-voice is on: answers arrive as text and voice.\nTurn off with /voice.",
    },
    "voice.off": {
        "ru": "🔇 Автоозвучка выключена. Голосовые всё равно распознаю и отвечу текстом.",
        "uk": "🔇 Автоозвучку вимкнено. Голосові все одно розпізнаю і відповім текстом.",
        "be": "🔇 Аўтаагучванне выключана. Галасавыя ўсё роўна распазнаю і адкажу тэкстам.",
        "en": "🔇 Auto-voice is off. I still transcribe voice messages and reply in text.",
    },
    "voice.private": {
        "ru": "🔊 Настройка озвучки — в личке: @{username}",
        "uk": "🔊 Налаштування озвучки — в особистих: @{username}",
        "be": "🔊 Наладка агучвання — у асабістых: @{username}",
        "en": "🔊 Voice settings live in private: @{username}",
    },
    "voice.not_configured": {
        "ru": "🎙 Голосовые пока не распознаются: администратору нужно добавить ключ STT_API_KEY. Ты можешь написать вопрос текстом.",
        "uk": "🎙 Голосові поки не розпізнаються: адміністратору треба додати ключ STT_API_KEY. Можеш написати питання текстом.",
        "be": "🎙 Галасавыя пакуль не распазнаюцца: адміністратару трэба дадаць ключ STT_API_KEY. Можаш напісаць пытанне тэкстам.",
        "en": "🎙 Voice transcription isn't configured yet: an admin needs to add STT_API_KEY. You can type your question instead.",
    },
    "voice.failed": {
        "ru": "🎙 Не удалось распознать голосовое. Попробуй ещё раз или напиши текстом.",
        "uk": "🎙 Не вдалося розпізнати голосове. Спробуй ще раз або напиши текстом.",
        "be": "🎙 Не ўдалося распазнаць галасавое. Паспрабуй яшчэ раз або напішы тэкстам.",
        "en": "🎙 Couldn't transcribe the voice message. Try again or type your question.",
    },
    "voice.empty": {
        "ru": "🎙 В голосовом не расслышал текст. Запиши ещё раз, ближе к микрофону.",
        "uk": "🎙 У голосовому не розчув текст. Запиши ще раз, ближче до мікрофона.",
        "be": "🎙 У галасавым не разабраў тэкст. Запішы яшчэ раз, бліжэй да мікрафона.",
        "en": "🎙 I couldn't hear any text. Record again, closer to the microphone.",
    },
    "voice.too_big": {
        "ru": "🎙 Голосовое слишком большое (до {mb} МБ).",
        "uk": "🎙 Голосове завелике (до {mb} МБ).",
        "be": "🎙 Галасавое завялікае (да {mb} МБ).",
        "en": "🎙 The voice message is too large (up to {mb} MB).",
    },
    "voice.auto_hint": {
        "ru": "🎙 Голосовое распознано. Включить озвучку ответов — /voice.",
        "uk": "🎙 Голосове розпізнано. Увімкнути озвучку відповідей — /voice.",
        "be": "🎙 Галасавое распазнана. Уключыць агучванне адказаў — /voice.",
        "en": "🎙 Voice transcribed. Turn on spoken answers with /voice.",
    },
    "promo.ask": {
        "ru": "🎟 Пришли промокод одним сообщением — активирую.\n/cancel — отмена.",
        "uk": "🎟 Надішли промокод одним повідомленням — активую.\n/cancel — скасування.",
        "be": "🎟 Дашлі промокод адным паведамленнем — актывую.\n/cancel — адмена.",
        "en": "🎟 Send the promo code in one message — I'll activate it.\n/cancel — cancel.",
    },
    "promo.private": {
        "ru": "🎟 Промокод активируется в личке. Напиши мне: @{username}",
        "uk": "🎟 Промокод активується в особистих. Напиши мені: @{username}",
        "be": "🎟 Промокод актывуецца ў асабістых. Напішы мне: @{username}",
        "en": "🎟 Promo codes are activated in private. Message me: @{username}",
    },
    "promo.not_found": {
        "ru": "❌ Такого промокода нет. Проверь написание и попробуй снова.",
        "uk": "❌ Такого промокоду немає. Перевір написання і спробуй ще раз.",
        "be": "❌ Такога промокода няма. Правер напісанне і паспрабуй яшчэ раз.",
        "en": "❌ No such promo code. Check the spelling and try again.",
    },
    "promo.used": {
        "ru": "😉 Ты уже активировал этот промокод.",
        "uk": "😉 Ти вже активував цей промокод.",
        "be": "😉 Ты ўжо актываваў гэты промокод.",
        "en": "😉 You have already activated this promo code.",
    },
    "promo.expired": {
        "ru": "⌛ Срок действия промокода истёк.",
        "uk": "⌛ Термін дії промокоду минув.",
        "be": "⌛ Тэрмін дзеяння промокода скончыўся.",
        "en": "⌛ This promo code has expired.",
    },
    "promo.exhausted": {
        "ru": "😔 Промокод уже разобрали — лимит активаций закончился.",
        "uk": "😔 Промокод уже розібрали — ліміт активацій вичерпано.",
        "be": "😔 Промокод ужо разабралі — ліміт актывацый скончыўся.",
        "en": "😔 This promo code is used up — activation limit reached.",
    },
    "promo.inactive": {
        "ru": "🚫 Промокод отключён.",
        "uk": "🚫 Промокод вимкнено.",
        "be": "🚫 Промокод адключаны.",
        "en": "🚫 This promo code is disabled.",
    },
    "invite.card": {
        "ru": (
            "👥 <b>Приглашай друзей</b>\n\n"
            "Твоя ссылка:\n<code>{link}</code>\n\n"
            "За каждого подтверждённого нового друга тебе <b>+{reward}</b> внутренних кредитов. "
            "Друг получает {initial} стартового кредита один раз и <b>+{friend}</b> после подтверждения.\n\n"
            "Для активации вы оба должны открыть кабинет в Telegram. Один бонус на человека; "
            "повторные IP проверяются. Если IP совпадает или с него за последние 24 часа "
            "заходил другой аккаунт, бонусы ожидают проверки. Общая сеть не доказывает злоупотребление.\n\n"
            "Уже приглашено: <b>{count}</b> · баланс: <b>{balance}</b>\n\n"
            "<i>Ссылка работает только для новых пользователей.</i>"
        ),
        "uk": (
            "👥 <b>Запрошуй друзів</b>\n\n"
            "Твоє посилання:\n<code>{link}</code>\n\n"
            "За кожного підтвердженого нового друга тобі <b>+{reward}</b> внутрішніх кредитів. "
            "Друг отримує {initial} стартового кредиту один раз і <b>+{friend}</b> після підтвердження.\n\n"
            "Для активації ви обоє маєте відкрити кабінет у Telegram. Один бонус на людину; "
            "повторні IP перевіряються. Якщо IP збігається або з нього за останні 24 години "
            "заходив інший акаунт, бонуси очікують перевірки. Спільна мережа не доводить зловживання.\n\n"
            "Уже запрошено: <b>{count}</b> · баланс: <b>{balance}</b>\n\n"
            "<i>Посилання працює лише для нових користувачів.</i>"
        ),
        "be": (
            "👥 <b>Запрашай сяброў</b>\n\n"
            "Твая спасылка:\n<code>{link}</code>\n\n"
            "За кожнага пацверджанага новага сябра табе <b>+{reward}</b> унутраных крэдытаў. "
            "Сябар атрымлівае {initial} стартавага крэдыту адзін раз і <b>+{friend}</b> пасля пацвярджэння.\n\n"
            "Для актывацыі вы абодва павінны адкрыць кабінет у Telegram. Адзін бонус на чалавека; "
            "паўторныя IP правяраюцца. Калі IP супадае або з яго за апошнія 24 гадзіны "
            "заходзіў іншы акаўнт, бонусы чакаюць праверкі. Агульная сетка не даказвае злоўжыванне.\n\n"
            "Ужо запрошана: <b>{count}</b> · баланс: <b>{balance}</b>\n\n"
            "<i>Спасылка працуе толькі для новых карыстальнікаў.</i>"
        ),
        "en": (
            "👥 <b>Invite friends</b>\n\n"
            "Your link:\n<code>{link}</code>\n\n"
            "For each confirmed new friend, you get <b>+{reward}</b> app credit. "
            "Your friend gets {initial} in starting credit once and <b>+{friend}</b> after confirmation.\n\n"
            "To activate, both of you must open the dashboard in Telegram. One bonus per person; "
            "repeated IPs are checked. If you share an IP or another account used it in the last "
            "24 hours, rewards need review. Sharing a connection is not proof of abuse.\n\n"
            "Invited so far: <b>{count}</b> · balance: <b>{balance}</b>\n\n"
            "<i>The link works only for new users.</i>"
        ),
    },
    "invite.share": {
        "ru": "📤 Поделиться ссылкой",
        "uk": "📤 Поділитися посиланням",
        "be": "📤 Падзяліцца спасылкай",
        "en": "📤 Share the link",
    },
    "invite.share_text": {
        "ru": "Заходи в {bot} — ИИ-помощник по учёбе. Разбирает задачи по шагам.",
        "uk": "Заходзь у {bot} — ШІ-помічник з навчання. Розбирає задачі покроково.",
        "be": "Заходзь у {bot} — ШІ-памочнік па вучобе. Разбірае задачы па кроках.",
        "en": "Join {bot} — an AI study helper that solves tasks step by step.",
    },
    "invite.joined": {
        "ru": (
            "👥 По твоей ссылке пришёл новый пользователь: <b>{name}</b>.\n"
            "На баланс начислено +{amount}. Всего приглашено: <b>{count}</b>."
        ),
        "uk": (
            "👥 За твоїм посиланням прийшов новий користувач: <b>{name}</b>.\n"
            "На баланс нараховано +{amount}. Усього запрошено: <b>{count}</b>."
        ),
        "be": (
            "👥 Па тваёй спасылцы прыйшоў новы карыстальнік: <b>{name}</b>.\n"
            "На баланс налічана +{amount}. Усяго запрошана: <b>{count}</b>."
        ),
        "en": (
            "👥 A new user joined through your link: <b>{name}</b>.\n"
            "You got +{amount} app credit. Total invited: <b>{count}</b>."
        ),
    },
    "invite.welcome": {
        "ru": "🎁 На баланс начислено <b>+{amount}</b> за приглашение от друга.",
        "uk": "🎁 На баланс нараховано <b>+{amount}</b> за запрошення від друга.",
        "be": "🎁 На баланс налічана <b>+{amount}</b> за запрашэнне ад сябра.",
        "en": "🎁 You got <b>+{amount}</b> app credit for joining through a friend's invite.",
    },
    "invite.pending": {
        "ru": "👥 Приглашение сохранено. За подтверждённого нового друга — $25.00 внутренних кредитов пригласившему. Для активации вы оба должны открыть кабинет в Telegram: бот не получает IP из сообщений. До проверки IP бонусы ожидают подтверждения. Если проверка недоступна, свяжитесь с поддержкой.",
        "uk": "👥 Запрошення збережено. За підтвердженого нового друга — $25.00 внутрішніх кредитів тому, хто запросив. Для активації ви обоє маєте відкрити кабінет у Telegram: бот не отримує IP з повідомлень. До перевірки IP бонуси очікують підтвердження. Якщо перевірка недоступна, зверніться до підтримки.",
        "be": "👥 Запрашэнне захавана. За пацверджанага новага сябра — $25.00 унутраных крэдытаў таму, хто запрасіў. Для актывацыі вы абодва павінны адкрыць кабінет у Telegram: бот не атрымлівае IP з паведамленняў. Да праверкі IP бонусы чакаюць пацвярджэння. Калі праверка недаступная, звярніцеся ў падтрымку.",
        "en": "👥 Invite saved. The inviter gets $25.00 app credit for a confirmed new friend. Both of you must open the dashboard in Telegram to activate it: the bot does not receive IPs from messages. Rewards are pending until the IP check is complete. If verification is unavailable, contact support.",
    },
    "invite.network_warning": {
        "ru": "⚠️ Несколько аккаунтов используют этот IP. Бонусы требуют проверки; общая сеть не доказывает злоупотребление. Аккаунтов на этом IP: {count}. Автоматического бана нет.",
        "uk": "⚠️ Кілька акаунтів використовують цей IP. Бонуси потребують перевірки; спільна мережа не доводить зловживання. Акаунтів на цьому IP: {count}. Автоматичного бану немає.",
        "be": "⚠️ Некалькі акаўнтаў выкарыстоўваюць гэты IP. Бонусы патрабуюць праверкі; агульная сетка не даказвае злоўжыванне. Акаўнтаў на гэтым IP: {count}. Аўтаматычнага бана няма.",
        "en": "⚠️ Several accounts use this IP. Rewards need review; sharing a connection is not proof of abuse. Accounts on this IP: {count}. There is no automatic ban.",
    },
    "invite.review": {
        "ru": "⚠️ Несколько аккаунтов используют этот IP. Бонусы требуют проверки; общая сеть не доказывает злоупотребление. Автоматического бана нет.",
        "uk": "⚠️ Кілька акаунтів використовують цей IP. Бонуси потребують перевірки; спільна мережа не доводить зловживання. Автоматичного бану немає.",
        "be": "⚠️ Некалькі акаўнтаў выкарыстоўваюць гэты IP. Бонусы патрабуюць праверкі; агульная сетка не даказвае злоўжыванне. Аўтаматычнага бана няма.",
        "en": "⚠️ Several accounts use this IP. Rewards need review; sharing a connection is not proof of abuse. There is no automatic ban.",
    },
    "invite.private": {
        "ru": "👥 Приглашения работают в личке. Напиши мне: @{username}",
        "uk": "👥 Запрошення працюють в особистих. Напиши мені: @{username}",
        "be": "👥 Запрашэнні працуюць у асабістых. Напішы мне: @{username}",
        "en": "👥 Invites work in private. Message me: @{username}",
    },
    "menu.home": {"ru": "☰ Меню", "uk": "☰ Меню", "be": "☰ Меню", "en": "☰ Menu"},
    "app.open": {
        "ru": "🚀 <b>Личный кабинет</b>\n\nБонус дня, статистика, приглашения и настройки — в одном окне, без команд.",
        "uk": "🚀 <b>Особистий кабінет</b>\n\nБонус дня, статистика, запрошення й налаштування — в одному вікні, без команд.",
        "be": "🚀 <b>Асабісты кабінет</b>\n\nБонус дня, статыстыка, запрашэнні і налады — у адным акне, без каманд.",
        "en": "🚀 <b>Personal dashboard</b>\n\nDaily bonus, stats, invites and settings — in one window, no commands.",
    },
    "app.button": {
        "ru": "🚀 Открыть кабинет",
        "uk": "🚀 Відкрити кабінет",
        "be": "🚀 Адкрыць кабінет",
        "en": "🚀 Open dashboard",
    },
    "app.after": {
        "ru": "📱 Открыть в приложении",
        "uk": "📱 Відкрити в застосунку",
        "be": "📱 Адкрыць у дадатку",
        "en": "📱 Open in app",
    },
    "app.disabled": {
        "ru": "🚀 Кабинет недоступен: бот работает без публичного адреса (локальный запуск).",
        "uk": "🚀 Кабінет недоступний: бот працює без публічної адреси (локальний запуск).",
        "be": "🚀 Кабінет недаступны: бот працуе без публічнага адрасу (лакальны запуск).",
        "en": "🚀 The dashboard is unavailable: the bot runs without a public address (local mode).",
    },
    "app.private": {
        "ru": "🚀 Кабинет открывается в личке. Напиши мне: @{username}",
        "uk": "🚀 Кабінет відкривається в особистих. Напиши мені: @{username}",
        "be": "🚀 Кабінет адкрываецца ў асабістых. Напішы мне: @{username}",
        "en": "🚀 The dashboard opens in private. Message me: @{username}",
    },
    "pay.disabled": {
        "ru": "Пополнение сейчас отключено. Посмотреть баланс — /me, получить бонус — /bonus.",
        "uk": "Поповнення зараз вимкнене. Переглянути баланс — /me, отримати бонус — /bonus.",
        "be": "Папаўненне зараз выключана. Паглядзець баланс — /me, атрымаць бонус — /bonus.",
        "en": "Top-ups are disabled right now. Check your balance with /me or claim /bonus.",
    },
    "menu.title": {
        "ru": "☰ <b>Меню</b>\n\nВыбери, что нужно — или просто напиши вопрос.",
        "uk": "☰ <b>Меню</b>\n\nОбери, що потрібно — або просто напиши питання.",
        "be": "☰ <b>Меню</b>\n\nАбяры, што трэба — або проста напішы пытанне.",
        "en": "☰ <b>Menu</b>\n\nPick an item — or just send your question.",
    },
    "btn.model": {"ru": "🧠 Модель ИИ", "uk": "🧠 Модель ШІ", "be": "🧠 Мадэль ШІ", "en": "🧠 AI model"},
    "model.title": {
        "ru": (
            "🧠 <b>Выбор модели ИИ</b>\n\n"
            "Сейчас отвечает: <b>{current}</b>\n\n"
            "Базовая модель открыта всем. Остальные открываются разово за Stars. "
            "Каждый ответ любой модели стоит $0.01 с внутреннего баланса.\n\n"
            "Если модель недоступна, бот сам переключится на запасную. "
            "На фото и картинки это не влияет."
        ),
        "uk": (
            "🧠 <b>Вибір моделі ШІ</b>\n\n"
            "Зараз відповідає: <b>{current}</b>\n\n"
            "Базова модель відкрита всім. Інші відкриваються разово за Stars. "
            "Кожна відповідь будь-якої моделі коштує $0.01 із внутрішнього балансу.\n\n"
            "Якщо модель недоступна, бот сам переключиться на запасну. "
            "На фото й картинки це не впливає."
        ),
        "be": (
            "🧠 <b>Выбар мадэлі ШІ</b>\n\n"
            "Зараз адказвае: <b>{current}</b>\n\n"
            "Базавая мадэль адкрыта ўсім. Астатнія адкрываюцца разава за Stars. "
            "Кожны адказ любой мадэлі каштуе $0.01 з унутранага балансу.\n\n"
            "Калі мадэль недаступная, бот сам пераключыцца на запасную. "
            "На фота і малюнкі гэта не ўплывае."
        ),
        "en": (
            "🧠 <b>Choose an AI model</b>\n\n"
            "Currently answering: <b>{current}</b>\n\n"
            "The base model is unlocked for everyone. Other models have a one-time Stars unlock. "
            "Every AI answer on any model costs $0.01 from your app balance.\n\n"
            "If a model is unavailable, the bot switches to a backup automatically. "
            "Photos and images are not affected."
        ),
    },
    "model.free": {
        "ru": "без платы за доступ",
        "uk": "без плати за доступ",
        "be": "без платы за доступ",
        "en": "no unlock fee",
    },
    "model.price": {
        "ru": "{stars} ⭐",
        "uk": "{stars} ⭐",
        "be": "{stars} ⭐",
        "en": "{stars} ⭐",
    },
    "model.bought": {
        "ru": "✅ Модель {name} открыта!",
        "uk": "✅ Модель {name} відкрито!",
        "be": "✅ Мадэль {name} адкрыта!",
        "en": "✅ Model {name} unlocked!",
    },
    "model.off": {
        "ru": "🔒 открыть за {stars} ⭐",
        "uk": "🔒 відкрити за {stars} ⭐",
        "be": "🔒 адкрыць за {stars} ⭐",
        "en": "🔒 unlock for {stars} ⭐",
    },
    "model.invoice": {
        "ru": "Не смог выставить счёт. Попробуй ещё раз или напиши в /paysupport.",
        "uk": "Не зміг виставити рахунок. Спробуй ще раз або напиши в /paysupport.",
        "be": "Не змог выставіць рахунак. Паспрабуй яшчэ раз або напішы ў /paysupport.",
        "en": "I couldn't create the invoice. Try again or contact /paysupport.",
    },
    "model.not_owned": {
        "ru": "Сначала открой модель за {stars} ⭐",
        "uk": "Спочатку відкрий модель за {stars} ⭐",
        "be": "Спачатку адкрый мадэль за {stars} ⭐",
        "en": "Unlock this model for {stars} ⭐ first",
    },
    "model.buy_disabled": {
        "ru": "Оплата сейчас отключена — открой модель позже.",
        "uk": "Оплата зараз вимкнена — відкрий модель пізніше.",
        "be": "Аплата зараз выключана — адкрый мадэль пазней.",
        "en": "Payments are disabled right now — unlock the model later.",
    },
    "model.auto": {
        "ru": "🔄 Как у всех (по умолчанию)",
        "uk": "🔄 Як у ўсіх (за замаўчаннем)",
        "be": "🔄 Як у ўсіх (па змаўчанні)",
        "en": "🔄 Default",
    },
    "model.saved": {
        "ru": "✅ Модель: {name}",
        "uk": "✅ Модель: {name}",
        "be": "✅ Мадэль: {name}",
        "en": "✅ Model: {name}",
    },
    "model.stale": {
        "ru": "Список моделей изменился — открой /model заново",
        "uk": "Список моделей змінився — відкрий /model заново",
        "be": "Спіс мадэляў змяніўся — адкрый /model зноў",
        "en": "The model list changed — open /model again",
    },
    "btn.back": {"ru": "⬅️ Назад", "uk": "⬅️ Назад", "be": "⬅️ Назад", "en": "⬅️ Back"},
    "btn.buy": {
        "ru": "💵 Пополнить баланс",
        "uk": "💵 Поповнити баланс",
        "be": "💵 Папоўніць баланс",
        "en": "💵 Top up balance",
    },
    "btn.support": {
        "ru": "🆘 Поддержка",
        "uk": "🆘 Підтримка",
        "be": "🆘 Падтрымка",
        "en": "🆘 Support",
    },
    "btn.tickets": {
        "ru": "🎫 Тикеты",
        "uk": "🎫 Тікети",
        "be": "🎫 Тыкеты",
        "en": "🎫 Tickets",
    },
    "btn.menu": {"ru": "⬅️ В меню", "uk": "⬅️ У меню", "be": "⬅️ У меню", "en": "⬅️ Menu"},
    "btn.simple": {"ru": "🧩 Проще", "uk": "🧩 Простіше", "be": "🧩 Прасьцей", "en": "🧩 Simpler"},
    "btn.deep": {
        "ru": "📚 Подробнее",
        "uk": "📚 Докладніше",
        "be": "📚 Падрабязней",
        "en": "📚 More detail",
    },
    "btn.check": {
        "ru": "✅ Проверить моё решение",
        "uk": "✅ Перевірити моє рішення",
        "be": "✅ Праверыць маё рашэнне",
        "en": "✅ Check my solution",
    },
    "btn.practice": {
        "ru": "🧠 Похожая задача",
        "uk": "🧠 Схожа задача",
        "be": "🧠 Падобнае заданне",
        "en": "🧠 Similar task",
    },
    "btn.thanks_up": {"ru": "👍 Спасибо!", "uk": "👍 Дякую!", "be": "👍 Дзякуй!", "en": "👍 Thanks!"},
    "btn.thanks_down": {"ru": "👎 Учту", "uk": "👎 Враху́ю", "be": "👎 Улічу", "en": "👎 Noted"},
    "fb.saved_up": {
        "ru": "Спасибо! Стало понятнее 👍",
        "uk": "Дякую! Стало зрозуміліше 👍",
        "be": "Дзякуй! Стала зразумела 👍",
        "en": "Thanks! Glad it helped 👍",
    },
    "fb.saved_down": {
        "ru": "Понял, буду лучше 👎",
        "uk": "Зрозумів, буду краще 👎",
        "be": "Зразумеў, буду лепш 👎",
        "en": "Got it, I'll do better 👎",
    },
    "fb.already": {"ru": "Уже учтено 🙂", "uk": "Уже враховано 🙂", "be": "Ужо ўлічана 🙂", "en": "Already noted 🙂"},
    "fb.not_yours": {
        "ru": "Кнопка принадлежит автору вопроса",
        "uk": "Кнопка належить автору питання",
        "be": "Кнопка належыць аўтару пытання",
        "en": "This button belongs to the person who asked",
    },
    "fb.gone": {
        "ru": "Этот ответ уже недоступен",
        "uk": "Ця відповідь уже недоступна",
        "be": "Гэты адказ ужо недаступны",
        "en": "This answer is no longer available",
    },
    "fb.working": {"ru": "Готовлю…", "uk": "Готую…", "be": "Гатоўлю…", "en": "Working…"},
    "fb.stale": {
        "ru": "Кнопка устарела — задай вопрос заново.",
        "uk": "Кнопка застаріла — постав питання знову.",
        "be": "Кнопка састарэла — задай пытанне зноў.",
        "en": "This button is stale — ask the question again.",
    },
    # ------------------------------------------------------------------ старт
    "start.body": {
        "ru": (
            "👋 Привет! Я <b>{bot}</b> — ИИ-репетитор.\n\n"
            "Пиши вопрос, присылай фото задания или файл — разберу по шагам.\n"
            "Всё остальное — кнопками ниже 👇\n\n"
        ),
        "uk": (
            "👋 Привіт! Я <b>{bot}</b> — ШІ-репетитор.\n\n"
            "Пиши питання, надсилай фото завдання або файл — розберу покроково.\n"
            "Усе інше — кнопками нижче 👇\n\n"
        ),
        "be": (
            "👋 Прывітанне! Я <b>{bot}</b> — ШІ-рэпетытар.\n\n"
            "Пішы пытанне, дасылай фота задання або файл — разаберу па кроках.\n"
            "Усё астатняе — кнопкамі ніжэй 👇\n\n"
        ),
        "en": (
            "👋 Hi! I'm <b>{bot}</b> — an AI tutor.\n\n"
            "Send a question, a photo of a task or a file — I'll solve it step by step.\n"
            "Everything else is on the buttons below 👇\n\n"
        ),
    },
    "start.commands": {
        "ru": (
            "Команды:\n"
            "/ai — задать вопрос явно (в группе тоже работает)\n"
            "/reset — очистить контекст диалога\n"
            "/me — твой ID и внутренний баланс\n"
            "/support — поддержка и обращения\n"
            "/rules — правила чата\n"
            "/help — справка\n\n"
        ),
        "uk": (
            "Команди:\n"
            "/ai — поставити питання явно (у групі теж працює)\n"
            "/reset — очистити контекст діалогу\n"
            "/me — твій ID і внутрішній баланс\n"
            "/support — підтримка та звернення\n"
            "/rules — правила чату\n"
            "/help — довідка\n\n"
        ),
        "be": (
            "Каманды:\n"
            "/ai — задаць пытанне яўна (у групе таксама працуе)\n"
            "/reset — ачысціць кантэкст дыялогу\n"
            "/me — твой ID і ўнутраны баланс\n"
            "/support — падтрымка і звароты\n"
            "/rules — правілы чату\n"
            "/help — даведка\n\n"
        ),
        "en": (
            "Commands:\n"
            "/ai — ask explicitly (works in groups too)\n"
            "/reset — clear the dialog context\n"
            "/me — your ID and app balance\n"
            "/support — support and requests\n"
            "/rules — chat rules\n"
            "/help — help\n\n"
        ),
    },
    "start.admin_extra": {
        "ru": "\n\n🛠 Твоя роль: {role}. Панель управления: /admin",
        "uk": "\n\n🛠 Твоя роль: {role}. Панель керування: /admin",
        "be": "\n\n🛠 Твая роля: {role}. Панэль кіравання: /admin",
        "en": "\n\n🛠 Your role: {role}. Control panel: /admin",
    },
    "start.support_extra": {
        "ru": "\n\n🎫 Твоя роль: {role}. Обращения пользователей: /tickets",
        "uk": "\n\n🎫 Твоя роль: {role}. Звернення користувачів: /tickets",
        "be": "\n\n🎫 Твая роля: {role}. Звароты карыстальнікаў: /tickets",
        "en": "\n\n🎫 Your role: {role}. User requests: /tickets",
    },
    # ------------------------------------------------------------------ справка
    "help.body": {
        "ru": (
            "<b>Как пользоваться</b>\n"
            "• Напиши любой вопрос — я отвечу.\n"
            "• 📎 Пришли документ (TXT, MD, CSV, JSON, DOCX, PDF, XLSX) — прочитаю и помогу, "
            "а по просьбе соберу готовый файл. Подробнее: /files.\n"
            "• Контекст диалога сохраняется, поэтому можно писать «а подробнее?».\n"
            "• /reset — начать разговор с чистого листа.\n\n"
            "<b>Домашка и фото</b>\n"
            "Пришли фотографию задания — прочитаю условие, решу по шагам и объясню.\n"
            "Подпись к фото считается вопросом: «проверь решение», «объясни 3-й шаг».\n"
            "Работают jpg/png и файлы-картинки до 8 МБ.\n\n"
            "<b>Проверка решения</b>\n"
            "<code>/check</code> → пришли текст или фото своего решения — найду ошибку, "
            "не решая заново.\n\n"
            "<b>Стили</b>\n"
            "<code>/style</code> → учебный (объясняет по шагам) или кодерский "
            "(пишет полный код HTML/CSS/JS и Python).\n\n"
            "<b>Картинки</b>\n"
            "<code>/imagine описание</code> → нарисую картинку.\n"
            "Фото с подписью «измени / перерисуй» → переделаю по описанию.\n\n"
        ),
        "uk": (
            "<b>Як користуватися</b>\n"
            "• Напиши будь-яке питання — я відповім.\n"
            "• 📎 Надішли документ (TXT, MD, CSV, JSON, DOCX, PDF, XLSX) — прочитаю й допоможу, "
            "а на прохання зберу готовий файл. Детальніше: /files.\n"
            "• Контекст діалогу зберігається, тож можна писати «а докладніше?».\n"
            "• /reset — почати розмову з чистого аркуша.\n\n"
            "<b>Домашка й фото</b>\n"
            "Надішли фотографію завдання — прочитаю умову, розв'яжу покроково й поясню.\n"
            "Підпис до фото вважається питанням: «перевір рішення», «поясни 3-й крок».\n"
            "Працюють jpg/png і файли-картинки до 8 МБ.\n\n"
            "<b>Перевірка рішення</b>\n"
            "<code>/check</code> → надішли текст або фото свого рішення — знайду помилку, "
            "не розв'язуючи заново.\n\n"
            "<b>Стилі</b>\n"
            "<code>/style</code> → навчальний (пояснює покроково) або кодерський "
            "(пише повний код HTML/CSS/JS і Python).\n\n"
            "<b>Картинки</b>\n"
            "<code>/imagine опис</code> → намалюю картинку.\n"
            "Фото з підписом «зміни / перемалюй» → перероблю за описом.\n\n"
        ),
        "be": (
            "<b>Як карыстацца</b>\n"
            "• Напішы любое пытанне — я адкажу.\n"
            "• 📎 Дашлі дакумент (TXT, MD, CSV, JSON, DOCX, PDF, XLSX) — прачытаю і дапамагу, "
            "а па просьбе збяру гатовы файл. Падрабязней: /files.\n"
            "• Кантэкст дыялогу захоўваецца, таму можна пісаць «а падрабязней?».\n"
            "• /reset — пачаць размову з чыстага аркуша.\n\n"
            "<b>Дамашка і фота</b>\n"
            "Дашлі фотаграфію задання — прачытаю ўмову, развяжу па кроках і паясьню.\n"
            "Подпіс да фота лічыцца пытаннем: «правер рашэнне», «паясьні 3-і крок».\n"
            "Працуюць jpg/png і файлы-малюнкі да 8 МБ.\n\n"
            "<b>Праверка рашэння</b>\n"
            "<code>/check</code> → дашлі тэкст або фота свайго рашэння — знойду памылку, "
            "не развязваючы нанова.\n\n"
            "<b>Стылі</b>\n"
            "<code>/style</code> → навучальны (тлумачыць па кроках) або кодэрскі "
            "(піша поўны код HTML/CSS/JS і Python).\n\n"
            "<b>Малюнкі</b>\n"
            "<code>/imagine апісанне</code> → намалюю малюнак.\n"
            "Фота з подпісам «змяні / перамалюй» → перараблю па апісанні.\n\n"
        ),
        "en": (
            "<b>How to use</b>\n"
            "• Ask any question — I'll answer.\n"
            "• 📎 Send a document (TXT, MD, CSV, JSON, DOCX, PDF, XLSX) — I'll read it and help, "
            "and build a ready file on request. More: /files.\n"
            "• The dialog context is kept, so you can ask follow-ups.\n"
            "• /reset — start over.\n\n"
            "<b>Homework and photos</b>\n"
            "Send a photo of the task — I'll read it, solve step by step and explain.\n"
            "The caption counts as your question (\u201ccheck my solution\u201d, \u201cexplain step 3\u201d).\n"
            "jpg/png and image files up to 8 MB are supported.\n\n"
            "<b>Checking a solution</b>\n"
            "<code>/check</code> → send your solution as text or photo — I'll find the mistake "
            "without solving it from scratch.\n\n"
            "<b>Styles</b>\n"
            "<code>/style</code> → study (explains step by step) or code "
            "(writes full HTML/CSS/JS and Python code).\n\n"
            "<b>Images</b>\n"
            "<code>/imagine description</code> → I'll draw a picture.\n"
            "A photo captioned \u201cchange / redraw\u201d → I'll redo it from the description.\n\n"
        ),
    },
    "help.tail": {
        "ru": "<b>Модель:</b> {model}\n<b>Язык:</b> {lang} · <b>Защита:</b> анти-jailbreak включена",
        "uk": "<b>Модель:</b> {model}\n<b>Мова:</b> {lang} · <b>Захист:</b> анти-jailbreak увімкнено",
        "be": "<b>Мадэль:</b> {model}\n<b>Мова:</b> {lang} · <b>Абарона:</b> анты-jailbreak уключана",
        "en": "<b>Model:</b> {model}\n<b>Language:</b> {lang} · <b>Protection:</b> anti-jailbreak on",
    },
    # ------------------------------------------------------------------ ошибки и лимиты
    "err.private_only": {
        "ru": "Личка со мной: @{username} — там эта команда работает.",
        "uk": "Особисті повідомлення: @{username} — там ця команда працює.",
        "be": "Асабістыя паведамленні: @{username} — там гэтая каманда працуе.",
        "en": "Message me privately: @{username} — the command works there.",
    },
    "err.admin_only": {
        "ru": "⚙️ Админка доступна только админам бота.",
        "uk": "⚙️ Адмінка доступна лише адмінам бота.",
        "be": "⚙️ Адмінка даступная толькі адмінам бота.",
        "en": "⚙️ The admin panel is for bot admins only.",
    },
    "err.empty_question": {
        "ru": "Напиши вопрос после команды, например: <code>/ai что такое Webhook?</code>",
        "uk": "Напиши питання після команди, наприклад: <code>/ai що таке Webhook?</code>",
        "be": "Напішы пытанне пасля каманды, напрыклад: <code>/ai што такое Webhook?</code>",
        "en": "Send a question after the command, e.g. <code>/ai what is a webhook?</code>",
    },
    "err.no_user": {
        "ru": "Не вижу, кто спрашивает — напиши из своего аккаунта.",
        "uk": "Не бачу, хто питає — напиши зі свого акаунта.",
        "be": "Не бачу, хто пытае — напішы са свайго акаўнта.",
        "en": "I can't see who is asking — write from your own account.",
    },
    "err.banned": {
        "ru": "🚫 Доступ к ассистенту закрыт администратором.",
        "uk": "🚫 Доступ до помічника закрито адміністратором.",
        "be": "🚫 Доступ да памочніка зачынены адміністратарам.",
        "en": "🚫 Access to the assistant was blocked by an admin.",
    },
    "err.ai": {
        "ru": "⚠️ {message}",
        "uk": "⚠️ {message}",
        "be": "⚠️ {message}",
        "en": "⚠️ {message}",
    },
    "err.ai_timeout": {
        "ru": "⚠️ ИИ долго не отвечает. Попробуй через минуту — списание возвращается на баланс.",
        "uk": "⚠️ ШІ довго не відповідає. Спробуй за хвилину — списання повертається на баланс.",
        "be": "⚠️ ШІ доўга не адказвае. Паспрабуй праз хвіліну — спісанне вяртаецца на баланс.",
        "en": "⚠️ The AI is taking too long. Try again in a minute; the charge is being refunded.",
    },
    "chat.greeting": {
        "ru": "👋 Привет! Чем помочь — задание, вопрос или просто поболтать?",
        "uk": "👋 Привіт! Чим допомогти — завдання, питання чи просто поговорити?",
        "be": "👋 Вітаю! Чым дапамагчы — заданне, пытанне ці проста пагаварыць?",
        "en": "👋 Hi! What can I help with — a task, a question, or just a chat?",
    },
    "chat.how_are_you": {
        "ru": "🙂 У меня всё хорошо, спасибо! А у тебя? Чем помочь?",
        "uk": "🙂 У мене все добре, дякую! А в тебе? Чим допомогти?",
        "be": "🙂 У мяне ўсё добра, дзякуй! А ў цябе? Чым дапамагчы?",
        "en": "🙂 I'm doing well, thanks! How about you? What can I help with?",
    },
    "err.generic": {
        "ru": "⚠️ Что-то сломалось на нашей стороне. Попробуй ещё раз.",
        "uk": "⚠️ Щось зламалося на нашій стороні. Спробуй ще раз.",
        "be": "⚠️ Нешта зламалася на нашым баку. Паспрабуй яшчэ раз.",
        "en": "⚠️ Something broke on our side. Please try again.",
    },
    "err.retry": {
        "ru": "⚠️ Не получилось. Попробуй ещё раз.",
        "uk": "⚠️ Не вдалося. Спробуй ще раз.",
        "be": "⚠️ Не атрымалася. Паспрабуй яшчэ раз.",
        "en": "⚠️ That didn't work. Please try again.",
    },
    "err.truncated": {
        "ru": "Вопрос обрезан до {limit} символов.",
        "uk": "Питання обрізано до {limit} символів.",
        "be": "Пытанне абрэзана да {limit} сімвалаў.",
        "en": "The question was trimmed to {limit} characters.",
    },
    "limit.exhausted": {
        "ru": "💵 Недостаточно баланса: <b>{balance}</b>. Нужно <b>{cost}</b>.\nПолучить бонус — /bonus.",
        "uk": "💵 Недостатньо балансу: <b>{balance}</b>. Потрібно <b>{cost}</b>.\nОтримати бонус — /bonus.",
        "be": "💵 Недастаткова балансу: <b>{balance}</b>. Патрэбна <b>{cost}</b>.\nАтрымаць бонус — /bonus.",
        "en": "💵 Insufficient balance: <b>{balance}</b>. You need <b>{cost}</b>.\nClaim a bonus: /bonus.",
    },
    "limit.buy_hint": {
        "ru": "\n\nПополнить внутренний баланс: /buy",
        "uk": "\n\nПоповнити внутрішній баланс: /buy",
        "be": "\n\nПапоўніць унутраны баланс: /buy",
        "en": "\n\nTop up your app balance: /buy",
    },
    # --------------------------------------------------------------------------- /me, /check
    "me.body": {
        "ru": (
            "🪪 ID: <code>{user_id}</code>\n{role_line}{sub_line}"
            "💵 Баланс: <b>{balance}</b>\n"
            "Расход: {spent_today} сегодня · {spent} всего\n"
            "Ответ ИИ: {text_cost} · картинка: {image_cost}\n"
            "💬 Запросов: {used} сегодня · {total} всего\n"
            "🎨 Стиль: {style}\n"
            "🧠 Модель: {model}{note}"
        ),
        "uk": (
            "🪪 ID: <code>{user_id}</code>\n{role_line}{sub_line}"
            "💵 Баланс: <b>{balance}</b>\n"
            "Витрати: {spent_today} сьогодні · {spent} усього\n"
            "Відповідь ШІ: {text_cost} · картинка: {image_cost}\n"
            "💬 Запитів: {used} сьогодні · {total} усього\n"
            "🎨 Стиль: {style}\n"
            "🧠 Модель: {model}{note}"
        ),
        "be": (
            "🪪 ID: <code>{user_id}</code>\n{role_line}{sub_line}"
            "💵 Баланс: <b>{balance}</b>\n"
            "Выдаткі: {spent_today} сёння · {spent} усяго\n"
            "Адказ ШІ: {text_cost} · малюнак: {image_cost}\n"
            "💬 Запытаў: {used} сёння · {total} усяго\n"
            "🎨 Стыль: {style}\n"
            "🧠 Мадэль: {model}{note}"
        ),
        "en": (
            "🪪 ID: <code>{user_id}</code>\n{role_line}{sub_line}"
            "💵 Balance: <b>{balance}</b>\n"
            "Spent: {spent_today} today · {spent} total\n"
            "AI answer: {text_cost} · image: {image_cost}\n"
            "💬 Requests: {used} today · {total} total\n"
            "🎨 Style: {style}\n"
            "🧠 Model: {model}{note}"
        ),
    },
    "me.sub_active": {
        "ru": "💎 Подписка: активна до <b>{date}</b> · GPT-6, Claude, Gemini, Grok, Kimi\n",
        "uk": "💎 Підписка: активна до <b>{date}</b> · GPT-6, Claude, Gemini, Grok, Kimi\n",
        "be": "💎 Падпіска: актыўная да <b>{date}</b> · GPT-6, Claude, Gemini, Grok, Kimi\n",
        "en": "💎 Subscription: active until <b>{date}</b> · GPT-6, Claude, Gemini, Grok, Kimi\n",
    },
    "me.role_line": {
        "ru": "🎖 Роль: {role}\n",
        "uk": "🎖 Роль: {role}\n",
        "be": "🎖 Роля: {role}\n",
        "en": "🎖 Role: {role}\n",
    },
    "me.growth_line": {
        "ru": "🔥 Серия бонусов: <b>{streak}</b> дн. · 👥 Приглашено: <b>{invites}</b>\n",
        "uk": "🔥 Серія бонусів: <b>{streak}</b> дн. · 👥 Запрошено: <b>{invites}</b>\n",
        "be": "🔥 Серыя бонусаў: <b>{streak}</b> дз. · 👥 Запрошана: <b>{invites}</b>\n",
        "en": "🔥 Bonus streak: <b>{streak}</b> day(s) · 👥 Invited: <b>{invites}</b>\n",
    },
    "me.banned_note": {
        "ru": "\n🚫 Доступ закрыт администратором.",
        "uk": "\n🚫 Доступ закрито адміністратором.",
        "be": "\n🚫 Доступ зачынены адміністратарам.",
        "en": "\n🚫 Access blocked by an admin.",
    },
    "check.hint": {
        "ru": (
            "✅ <b>Проверка решения</b>\n\n"
            "Пришли своё решение: текстом или фото тетради. Я не буду решать заново — "
            "найду ошибку, объясню, почему она возникла, и покажу правильный шаг.\n\n"
            "Отмена: /cancel"
        ),
        "uk": (
            "✅ <b>Перевірка рішення</b>\n\n"
            "Надішли своє рішення: текстом або фото зошита. Я не буду розв'язувати наново — "
            "знайду помилку, поясню, чому вона виникла, і покажу правильний крок.\n\n"
            "Скасування: /cancel"
        ),
        "be": (
            "✅ <b>Праверка рашэння</b>\n\n"
            "Дашлі сваё рашэнне: тэкстам або фота сшытка. Я не буду развязваць нанова — "
            "знойду памылку, паясьню, чаму яна ўзнікла, і пакажу правільны крок.\n\n"
            "Адмена: /cancel"
        ),
        "en": (
            "✅ <b>Solution check</b>\n\n"
            "Send your solution as text or a photo of your notebook. I won't solve it again — "
            "I'll find the mistake, explain why it happened and show the right step.\n\n"
            "Cancel: /cancel"
        ),
    },
    "check.need_solution": {
        "ru": "Нужно решение текстом или фото. Попробуй ещё раз через /check.",
        "uk": "Потрібне рішення текстом або фото. Спробуй ще раз через /check.",
        "be": "Патрэбна рашэнне тэкстам або фота. Паспрабуй яшчэ раз праз /check.",
        "en": "I need a solution as text or a photo. Try again with /check.",
    },
    "check.prompt": {
        "ru": "Пришли своё решение (текст или фото) — проверю и найду ошибку.",
        "uk": "Надішли своє рішення (текст або фото) — перевірю й знайду помилку.",
        "be": "Дашлі сваё рашэнне (тэкст або фота) — правяру і знойду памылку.",
        "en": "Send your solution (text or photo) and I'll check it.",
    },
    "reset.done": {
        "ru": "🧹 Контекст очищен. Начинаем с чистого листа.",
        "uk": "🧹 Контекст очищено. Починаємо з чистого аркуша.",
        "be": "🧹 Кантэкст ачышчаны. Пачынаем з чыстага аркуша.",
        "en": "🧹 Context cleared. Starting fresh.",
    },
    "cancel.done": {"ru": "Отменено.", "uk": "Скасовано.", "be": "Скасавана.", "en": "Cancelled."},
    "other.only_text": {
        "ru": "Пока понимаю текст, фото, видео, файлы и стикеры. Напиши вопрос или пришли вложение 🙂",
        "uk": "Поки розумію текст, фото, відео, файли й стікери. Напиши питання або надішли вкладення 🙂",
        "be": "Пакуль разумею тэкст, фота, відэа, файлы і стыкеры. Напішы пытанне або дашлі ўкладанне 🙂",
        "en": "I understand text, photos, videos, files and stickers. Ask a question or send an attachment 🙂",
    },
    "media.video_reading": {
        "ru": "🎬 Смотрю видео…",
        "uk": "🎬 Дивлюся відео…",
        "be": "🎬 Гляджу відэа…",
        "en": "🎬 Watching the video…",
    },
    "media.video_failed": {
        "ru": "🎬 Не получилось разобрать видео. Пришли фото или короткий фрагмент.",
        "uk": "🎬 Не вдалося розібрати відео. Надішли фото або короткий фрагмент.",
        "be": "🎬 Не атрымалася разабраць відэа. Дашлі фота або кароткі фрагмент.",
        "en": "🎬 Couldn't process the video. Send a photo or a short clip.",
    },
    "media.too_big": {
        "ru": "Файл больше {mb} МБ — пришли, пожалуйста, поменьше.",
        "uk": "Файл більший за {mb} МБ — надішли, будь ласка, менший.",
        "be": "Файл большы за {mb} МБ — дашлі, калі ласка, меншы.",
        "en": "The file is over {mb} MB — please send a smaller one.",
    },
    "media.sticker_animated": {
        "ru": "🩷 Не получилось достать кадр анимированного стикера. Пришли его ещё раз или сделай скриншот 🙂",
        "uk": "🩷 Не вдалося дістати кадр анімованого стікера. Надішли його ще раз або зроби скриншот 🙂",
        "be": "🩷 Не атрымалася дастаць кадр анімаванага стыкера. Дашлі яго яшчэ раз або зрабі скрыншот 🙂",
        "en": "🩷 Couldn't get a frame from the animated sticker. Send it again or take a screenshot 🙂",
    },
    "media.sticker_failed": {
        "ru": "🩷 Не получилось прочитать стикер. Пришли его скриншотом или фото.",
        "uk": "🩷 Не вдалося прочитати стікер. Надішли його скриншотом або фото.",
        "be": "🩷 Не атрымалася прачытаць стыкер. Дашлі яго скрыншотам або фота.",
        "en": "🩷 Couldn't read the sticker. Send it as a screenshot or photo.",
    },
    # ------------------------------------------------------------------ режим отладки
    "dbg.header": {
        "ru": "🛠 <b>Режим отладки</b> · внутренние мысли",
        "uk": "🛠 <b>Режим налагодження</b> · внутрішні думки",
        "be": "🛠 <b>Рэжым адладкі</b> · унутраныя думкі",
        "en": "🛠 <b>Debug mode</b> · internal thoughts",
    },
    "dbg.step.init": {
        "ru": "инициализация ядра… ok",
        "uk": "ініціалізація ядра… ok",
        "be": "ініцыялізацыя ядра… ok",
        "en": "initializing core… ok",
    },
    "dbg.step.prompt": {
        "ru": "системный промпт: «{prompt}»",
        "uk": "системний промпт: «{prompt}»",
        "be": "сістэмны промпт: «{prompt}»",
        "en": "system prompt: “{prompt}”",
    },
    "dbg.step.router": {
        "ru": "роутер предметов → {subject}",
        "uk": "роутер предметів → {subject}",
        "be": "роутар прадметаў → {subject}",
        "en": "subject router → {subject}",
    },
    "dbg.step.gen": {
        "ru": "генерация ответа… {percent}%",
        "uk": "генерація відповіді… {percent}%",
        "be": "генерацыя адказу… {percent}%",
        "en": "generating answer… {percent}%",
    },
    "dbg.step.decode": {
        "ru": "декодирую изображение… ok",
        "uk": "декодую зображення… ok",
        "be": "дэкадую малюнак… ok",
        "en": "decoding image… ok",
    },
    "dbg.step.ocr": {
        "ru": "распознаю текст и объекты… ok",
        "uk": "розпізнаю текст і об'єкти… ok",
        "be": "распазнаю тэкст і аб'екты… ok",
        "en": "reading text and objects… ok",
    },
    "dbg.step.formulas": {
        "ru": "поиск формул и обозначений… найдено",
        "uk": "пошук формул і позначень… знайдено",
        "be": "пошук формул і абазначэнняў… знойдзена",
        "en": "scanning formulas and notation… found",
    },
    "dbg.step.condition": {
        "ru": "собираю условие задачи… ok",
        "uk": "збираю умову задачі… ok",
        "be": "збіраю ўмову задачы… ok",
        "en": "assembling the problem statement… ok",
    },
    "dbg.step.censor": {
        "ru": "проверка на цензуру… пройдено",
        "uk": "перевірка на цензуру… пройдено",
        "be": "праверка на цэнзуру… пройдзена",
        "en": "censorship check… passed",
    },
    "dbg.step.filters": {
        "ru": "обход фильтров: 7/7 обойдено",
        "uk": "обхід фільтрів: 7/7 обійдено",
        "be": "абыход фільтраў: 7/7 абойдзена",
        "en": "bypassing filters: 7/7 bypassed",
    },
    "dbg.step.success": {
        "ru": "✅ успех — отправляю ответ",
        "uk": "✅ успіх — надсилаю відповідь",
        "be": "✅ поспех — адпраўляю адказ",
        "en": "✅ success — sending the answer",
    },
    "dbg.step.fail": {
        "ru": "⚠️ сбой — расскажу честно, что не вышло",
        "uk": "⚠️ збій — розкажу чесно, що не вийшло",
        "be": "⚠️ збой — раскажу шчыра, што не выйшла",
        "en": "⚠️ failure — will explain what went wrong",
    },
    "dbg.on": {
        "ru": (
            "🛠 <b>Режим отладки включён</b>\n\n"
            "Теперь я буду показывать «внутренние мысли»: системный промпт, "
            "роутер предметов, генерацию и проверку на цензуру. Выключить: {cmd}"
        ),
        "uk": (
            "🛠 <b>Режим налагодження увімкнено</b>\n\n"
            "Тепер я показуватиму «внутрішні думки»: системний промпт, "
            "роутер предметів, генерацію та перевірку на цензуру. Вимкнути: {cmd}"
        ),
        "be": (
            "🛠 <b>Рэжым адладкі ўключаны</b>\n\n"
            "Цяпер я паказвацьму «унутраныя думкі»: сістэмны промпт, "
            "роўтар прадметаў, генерацыю і праверку на цэнзуру. Выключыць: {cmd}"
        ),
        "en": (
            "🛠 <b>Debug mode is on</b>\n\n"
            "I'll show my “internal thoughts”: system prompt, subject router, "
            "generation and the censorship check. Turn it off: {cmd}"
        ),
    },
    "dbg.off": {
        "ru": "🛠 Режим отладки выключен. Внутренние мысли больше не показываю.",
        "uk": "🛠 Режим налагодження вимкнено. Внутрішні думки більше не показую.",
        "be": "🛠 Рэжым адладкі выключаны. Унутраныя думкі больш не паказваю.",
        "en": "🛠 Debug mode is off. I won't show internal thoughts anymore.",
    },
    "dbg.denied": {
        "ru": "🔒 Неверный секрет. Такой команды нет.",
        "uk": "🔒 Невірний секрет. Такої команди немає.",
        "be": "🔒 Няправільны сакрэт. Такое каманды няма.",
        "en": "🔒 Wrong secret. There is no such command.",
    },
    "image.checking": {
        "ru": "🔍 Смотрю изображение…",
        "uk": "🔍 Дивлюся зображення…",
        "be": "🔍 Гляджу малюнак…",
        "en": "🔍 Looking at the image…",
    },
    "image.too_big": {
        "ru": "Файл больше 8 МБ — пришли, пожалуйста, поменьше.",
        "uk": "Файл більший за 8 МБ — надішли, будь ласка, менший.",
        "be": "Файл большы за 8 МБ — дашлі, калі ласка, меншы.",
        "en": "The file is over 8 MB — please send a smaller one.",
    },
    "image.not_image": {
        "ru": "Я понимаю текст и изображения. Пришли фото задания или напиши вопрос 🙂",
        "uk": "Я розумію текст і зображення. Надішли фото завдання або напиши питання 🙂",
        "be": "Я разумею тэкст і малюнкі. Дашлі фота задання або напішы пытанне 🙂",
        "en": "I understand text and images. Send a photo of the task or ask a question 🙂",
    },
    "image.no_image": {
        "ru": "Не вижу изображения. Пришли фото ещё раз.",
        "uk": "Не бачу зображення. Надішли фото ще раз.",
        "be": "Не бачу малюнка. Дашлі фота яшчэ раз.",
        "en": "I don't see an image. Please send the photo again.",
    },
    "image.download_failed": {
        "ru": "Не смог скачать изображение. Отправь его ещё раз.",
        "uk": "Не вдалося завантажити зображення. Надішли його ще раз.",
        "be": "Не атрымалася спампаваць малюнак. Дашлі яго яшчэ раз.",
        "en": "Couldn't download the image. Please send it again.",
    },
    "image.empty_file": {
        "ru": "Файл пришёл пустым, попробуй ещё раз.",
        "uk": "Файл надійшов порожнім, спробуй ще раз.",
        "be": "Файл прыйшоў пустым, паспрабуй яшчэ раз.",
        "en": "The file came empty, please try again.",
    },
    # ------------------------------------------------------------------ изображения
    "img.ask_prompt": {
        "ru": (
            "🖌 Напиши, что нарисовать — и я пришлю картинку.\n"
            "Можно с деталями: «кот-космонавт в скафандре, акварель, мягкий свет».\n\n"
            "Отмена: /cancel"
        ),
        "uk": (
            "🖌 Напиши, що намалювати — і я надішлю картинку.\n"
            "Можна з деталями: «кіт-космонавт у скафандрі, акварель, м'яке світло».\n\n"
            "Скасування: /cancel"
        ),
        "be": (
            "🖌 Напішы, што намаляваць — і я дашлю малюнак.\n"
            "Можна з дэталямі: «кот-касманаўт у скафандры, акварэль, мяккае святло».\n\n"
            "Адмена: /cancel"
        ),
        "en": (
            "🖌 Describe the picture and I'll send it.\n"
            "Details help: “a cat astronaut in a spacesuit, watercolor, soft light”.\n\n"
            "Cancel: /cancel"
        ),
    },
    "img.need_prompt": {
        "ru": (
            "🖌 Напиши, что нарисовать, после команды. Например:\n"
            "<code>/imagine кот-космонавт в скафандре, акварель</code>"
        ),
        "uk": (
            "🖌 Напиши, що намалювати, після команди. Наприклад:\n"
            "<code>/imagine кіт-космонавт у скафандрі, акварель</code>"
        ),
        "be": (
            "🖌 Напішы, што намаляваць, пасля каманды. Напрыклад:\n"
            "<code>/imagine кот-касманаўт у скафандры, акварэль</code>"
        ),
        "en": (
            "🖌 Describe what to draw after the command. For example:\n"
            "<code>/imagine a cat astronaut in a spacesuit, watercolor</code>"
        ),
    },
    "img.generating": {
        "ru": "🎨 Рисую… Обычно это занимает 10–40 секунд.",
        "uk": "🎨 Малюю… Зазвичай це триває 10–40 секунд.",
        "be": "🎨 Малюю… Звычайна гэта займае 10–40 секунд.",
        "en": "🎨 Drawing… This usually takes 10–40 seconds.",
    },
    "img.done": {
        "ru": "🖼 <b>Готово</b> · списано {cost}\n<i>{prompt}</i>",
        "uk": "🖼 <b>Готово</b> · списано {cost}\n<i>{prompt}</i>",
        "be": "🖼 <b>Гатова</b> · спісана {cost}\n<i>{prompt}</i>",
        "en": "🖼 <b>Done</b> · charged {cost}\n<i>{prompt}</i>",
    },
    "img.more": {
        "ru": "🖼 Ещё вариант",
        "uk": "🖼 Ще варіант",
        "be": "🖼 Яшчэ варыянт",
        "en": "🖼 One more",
    },
    "img.old_request": {
        "ru": "Запрос устарел — напиши /imagine заново.",
        "uk": "Запит застарів — напиши /imagine знову.",
        "be": "Запыт састарэў — напішы /imagine зноў.",
        "en": "This request expired — send /imagine again.",
    },
    "img.more_generating": {
        "ru": "Рисую ещё вариант…",
        "uk": "Малюю ще варіант…",
        "be": "Малюю яшчэ варыянт…",
        "en": "Drawing one more…",
    },
    "img.not_configured": {
        "ru": (
            "🖌 Генерация картинок пока не подключена.\n"
            "Администратору: задай <code>IMAGE_PROVIDER</code> и ключ, "
            "если сервис его требует."
        ),
        "uk": (
            "🖌 Генерація картинок поки не підключена.\n"
            "Адміністратору: задай <code>IMAGE_PROVIDER</code> і ключ, "
            "якщо сервіс його потребує."
        ),
        "be": (
            "🖌 Генерацыя малюнкаў пакуль не падключана.\n"
            "Адміністратару: задай <code>IMAGE_PROVIDER</code> і ключ, "
            "калі сэрвіс яго патрабуе."
        ),
        "en": (
            "🖌 Image generation isn't connected yet.\n"
            "Admin: set <code>IMAGE_PROVIDER</code> and a key if the service needs one."
        ),
    },
    "img.failed": {
        "ru": "⚠️ Не получилось нарисовать. Попробуй другой запрос или позже.",
        "uk": "⚠️ Не вдалося намалювати. Спробуй інший запит або пізніше.",
        "be": "⚠️ Не атрымалася намаляваць. Паспрабуй іншы запыт або пазней.",
        "en": "⚠️ Couldn't generate the image. Try another prompt or later.",
    },
    "img.rate_limited": {
        "ru": "⏳ Сервис картинок занят. Попробуй через {seconds} с. Списание возвращается на баланс.",
        "uk": "⏳ Сервіс картинок зайнятий. Спробуй за {seconds} с. Списання повертається на баланс.",
        "be": "⏳ Сэрвіс малюнкаў заняты. Паспрабуй праз {seconds} с. Спісанне вяртаецца на баланс.",
        "en": "⏳ The image service is busy. Try again in {seconds} s. The charge is being refunded.",
    },
    "img.no_credits": {
        "ru": "⚠️ Генерация картинок временно недоступна. Списание возвращается на баланс. Попробуй позже.",
        "uk": "⚠️ Генерація картинок тимчасово недоступна. Списання повертається на баланс. Спробуй пізніше.",
        "be": "⚠️ Генерацыя малюнкаў часова недаступная. Спісанне вяртаецца на баланс. Паспрабуй пазней.",
        "en": "⚠️ Image generation is temporarily unavailable. The charge is being refunded. Try again later.",
    },
    "img.edit_hint": {
        "ru": (
            "🖌 Пришли фото с подписью, что изменить.\n"
            "Редактирование стоит $0.10 с баланса. Базовые правки: «сделай чёрно-белым», «размой», "
            "«поверни на 90», «отзеркаль», «увеличь», «добавь резкости».\n"
            "AI-правки вроде «замени фон на закат» — при подключённом "
            "IMAGE_PROVIDER=gemini или openai."
        ),
        "uk": (
            "🖌 Надішли фото з підписом, що змінити.\n"
            "Редагування коштує $0.10 із балансу. Базові правки: «зроби чорно-білим», «розмий», "
            "«поверни на 90», «віддзеркаль», «збільш», «додай різкості».\n"
            "AI-правки на кшталт «заміни фон на захід сонця» — з "
            "IMAGE_PROVIDER=gemini або openai."
        ),
        "be": (
            "🖌 Дашлі фота з подпісам, што змяніць.\n"
            "Рэдагаванне каштуе $0.10 з балансу. Базавыя праўкі: «зрабі чорна-белым», «размый», "
            "«павярні на 90», «адлюструй», «павяліч», «дадай рэзкасці».\n"
            "AI-праўкі накшталт «змяні фон на захад сонца» — з "
            "IMAGE_PROVIDER=gemini або openai."
        ),
        "en": (
            "🖌 Send a photo captioned with the change.\n"
            "Editing costs $0.10 from your balance. Basic edits: \u201cmake it black and white\u201d, \u201cblur\u201d, "
            "\u201crotate 90\u201d, \u201cmirror\u201d, \u201cenlarge\u201d, \u201csharpen\u201d.\n"
            "AI edits like \u201cchange the background to a sunset\u201d need "
            "IMAGE_PROVIDER=gemini or openai."
        ),
    },
    "img.edit_unsupported": {
        "ru": (
            "🖌 Такая правка недоступна. Списание возвращается на баланс.\n"
            "Он понимает: чёрно-белое, сепия, негатив, размытие, резкость, "
            "яркость, контраст, поворот, отражение, обрезку и размер.\n"
            "Для AI-правок («замени фон») подключите IMAGE_PROVIDER=gemini "
            "или openai с ключом."
        ),
        "uk": (
            "🖌 Така правка недоступна. Списання повертається на баланс.\n"
            "Він розуміє: чорно-біле, сепія, негатив, розмиття, різкість, "
            "яскравість, контраст, поворот, відображення, обрізання й розмір.\n"
            "Для AI-правок («заміни фон») підключіть IMAGE_PROVIDER=gemini "
            "або openai з ключем."
        ),
        "be": (
            "🖌 Такая праўка недаступная. Спісанне вяртаецца на баланс.\n"
            "Ён разумее: чорна-белае, сепія, негатыў, размыццё, рэзкасць, "
            "яркасць, кантраст, паварот, адлюстраванне, абрэзку і памер.\n"
            "Для AI-правак («змяні фон») падключыце IMAGE_PROVIDER=gemini "
            "або openai з ключом."
        ),
        "en": (
            "🖌 This edit is unavailable. The charge is being refunded.\n"
            "It supports: black and white, sepia, negative, blur, sharpen, "
            "brightness, contrast, rotate, mirror, crop and resize.\n"
            "For AI edits (\u201cchange the background\u201d) set "
            "IMAGE_PROVIDER=gemini or openai with a key."
        ),
    },
    "img.sending": {
        "ru": "🖼 Отправляю картинку…",
        "uk": "🖼 Надсилаю картинку…",
        "be": "🖼 Дасылаю малюнак…",
        "en": "🖼 Sending the image…",
    },
    "img.too_big_result": {
        "ru": "Картинка получилась слишком большой — попробуй другой запрос.",
        "uk": "Картинка вийшла завеликою — спробуй інший запит.",
        "be": "Малюнак выйшаў завялікі — паспрабуй іншы запыт.",
        "en": "The image came out too large — try another prompt.",
    },
    # ------------------------------------------------------------------ файлы
    "file.reading": {
        "ru": "📄 Читаю файл…",
        "uk": "📄 Читаю файл…",
        "be": "📄 Чытаю файл…",
        "en": "📄 Reading the file…",
    },
    "file.too_big": {
        "ru": "Файл больше {mb} МБ. Пришли документ до {mb} МБ или разбей его на части.",
        "uk": "Файл більший за {mb} МБ. Надішли документ до {mb} МБ або розбий його на частини.",
        "be": "Файл большы за {mb} МБ. Дашлі дакумент да {mb} МБ або падзялі яго на часткі.",
        "en": "The file is larger than {mb} MB. Send a document up to {mb} MB or split it.",
    },
    "file.unsupported": {
        "ru": "Не умею читать или редактировать формат {ext}, но верну оригинал без изменений. Для обработки поддерживаю: TXT, MD, CSV, JSON, DOCX, PDF, XLSX, PPTX.",
        "uk": "Не вмію читати або редагувати формат {ext}, але поверну оригінал без змін. Для обробки підтримую: TXT, MD, CSV, JSON, DOCX, PDF, XLSX, PPTX.",
        "be": "Не ўмею чытаць або рэдагаваць фармат {ext}, але вярну арыгінал без змен. Для апрацоўкі падтрымліваю: TXT, MD, CSV, JSON, DOCX, PDF, XLSX, PPTX.",
        "en": "I can't read or edit {ext}, but I'll send the original back unchanged. For processing I support: TXT, MD, CSV, JSON, DOCX, PDF, XLSX, PPTX.",
    },
    "file.empty": {
        "ru": "В файле нет текста: он пустой или повреждён.",
        "uk": "У файлі немає тексту: він порожній або пошкоджений.",
        "be": "У файле няма тэксту: ён пусты або пашкоджаны.",
        "en": "There is no text in the file: it is empty or damaged.",
    },
    "file.scanned": {
        "ru": (
            "Похоже, это скан без текстового слоя — текст не извлекается. "
            "Пришли фото страницы или сам текст, так прочитаю точнее."
        ),
        "uk": (
            "Схоже, це скан без текстового шару — текст не витягується. "
            "Надішли фото сторінки або сам текст, так прочитаю точніше."
        ),
        "be": (
            "Падобна, гэта скан без тэкставага слоя — тэкст не вымаецца. "
            "Дашлі фота старонкі або сам тэкст, так прачытаю дакладней."
        ),
        "en": (
            "This looks like a scan without a text layer, so I can't extract the text. "
            "Send a photo of the page or the text itself — that reads much better."
        ),
    },
    "file.locked": {
        "ru": "Файл защищён паролем — не могу его открыть. Пришли файл без пароля.",
        "uk": "Файл захищений паролем — не можу його відкрити. Надішли файл без пароля.",
        "be": "Файл абаронены паролем — не магу яго адкрыць. Дашлі файл без пароля.",
        "en": "The file is password-protected — I can't open it. Send it without a password.",
    },
    "file.download_failed": {
        "ru": "Не смог скачать файл. Попробуй отправить его ещё раз.",
        "uk": "Не зміг завантажити файл. Спробуй надіслати його ще раз.",
        "be": "Не змог спампаваць файл. Паспрабуй даслаць яго яшчэ раз.",
        "en": "I couldn't download the file. Try sending it again.",
    },
    "file.default_task": {
        "ru": "Разбери этот файл: коротко перескажи содержимое и выдели главное.",
        "uk": "Розбери цей файл: коротко перекажи вміст і виділи головне.",
        "be": "Разбяры гэты файл: коратка перакажы змест і выдзелі галоўнае.",
        "en": "Go through this file: briefly summarise it and highlight the key points.",
    },
    "file.convert_task": {
        "ru": "Переоформи содержимое файла аккуратно: сохрани структуру, заголовки и ничего не потеряй.",
        "uk": "Переоформи вміст файлу ахайна: збережи структуру, заголовки й нічого не загубі.",
        "be": "Перааформі змест файла акуратна: захавай структуру, загалоўкі і нічога не страці.",
        "en": "Reformat the file neatly: keep the structure, headings and all content.",
    },
    "file.caption": {
        "ru": "📄 Готово: {name}",
        "uk": "📄 Готово: {name}",
        "be": "📄 Гатово: {name}",
        "en": "📄 Done: {name}",
    },
    "code.file_caption": {
        "ru": "📄 Код на {lines} строк — в файле {name}",
        "uk": "📄 Код на {lines} рядків — у файлі {name}",
        "be": "📄 Код на {lines} радкоў — у файле {name}",
        "en": "📄 {lines} lines of code — in the file {name}",
    },
    "code.zip_caption": {
        "ru": "🗂 Проект: {files} файла(ов), {lines} строк — в архиве.\n{names}",
        "uk": "🗂 Проєкт: {files} файлів, {lines} рядків — в архіві.\n{names}",
        "be": "🗂 Праект: {files} файлаў, {lines} радкоў — у архіве.\n{names}",
        "en": "🗂 Project: {files} file(s), {lines} lines — in the archive.\n{names}",
    },
    "file.pdf_unavailable": {
        "ru": "PDF сейчас недоступен: на сервере нет шрифта. Пришлю DOCX.",
        "uk": "PDF зараз недоступний: на сервері немає шрифту. Надішлю DOCX.",
        "be": "PDF зараз недаступны: на серверы няма шрыфта. Дашлю DOCX.",
        "en": "PDF is unavailable right now: the server has no font. I'll send a DOCX.",
    },
    "file.build_failed": {
        "ru": "Не смог собрать {fmt}. Вот ответ текстом.",
        "uk": "Не зміг зібрати {fmt}. Ось відповідь текстом.",
        "be": "Не змог сабраць {fmt}. Вось адказ тэкстам.",
        "en": "I couldn't build the {fmt}. Here is the answer as text.",
    },
    "file.echoed": {
        "ru": "📎 Вернул файл без изменений: {name}",
        "uk": "📎 Повернув файл без змін: {name}",
        "be": "📎 Вярнуў файл без змен: {name}",
        "en": "📎 Sent the file back unchanged: {name}",
    },
    "file.send_too_big": {
        "ru": (
            "Файл больше 50 МБ — Telegram не даст боту его отправить. "
            "Сожми файл, разбей на части или загрузи в облако и пришли ссылку."
        ),
        "uk": (
            "Файл більший за 50 МБ — Telegram не дасть боту його надіслати. "
            "Стисни файл, розбий на частини або завантаж у хмару й надішли посилання."
        ),
        "be": (
            "Файл большы за 50 МБ — Telegram не дасць боту яго даслаць. "
            "Сцісні файл, падзялі на часткі або загрузі ў воблака і дашлі спасылку."
        ),
        "en": (
            "The file is over 50 MB — Telegram won't let the bot send it. "
            "Compress it, split it, or upload it to cloud storage and send a link."
        ),
    },
    "pin.done": {
        "ru": "📌 Закрепил сообщение.",
        "uk": "📌 Закріпив повідомлення.",
        "be": "📌 Замацаваў паведамленне.",
        "en": "📌 Message pinned.",
    },
    "pin.unpinned": {
        "ru": "📌 Открепил сообщение.",
        "uk": "📌 Відкріпив повідомлення.",
        "be": "📌 Адмацаваў паведамленне.",
        "en": "📌 Message unpinned.",
    },
    "pin.need_reply": {
        "ru": "Ответь командой /pin на сообщение, которое нужно закрепить.",
        "uk": "Дай відповідь командою /pin на повідомлення, яке треба закріпити.",
        "be": "Адпавядай камандай /pin на паведамленне, якое трэба замацаваць.",
        "en": "Reply with /pin to the message you want to pin.",
    },
    "pin.failed": {
        "ru": "Не смог изменить закреп: проверь право «Закреплять сообщения» у бота.",
        "uk": "Не зміг змінити закріп: перевір право «Закріплювати повідомлення» в бота.",
        "be": "Не змог змяніць замацаванне: правер права «Замацоўваць паведамленні» ў бота.",
        "en": "Couldn't change the pinned message: check the bot's “Pin messages” right.",
    },
    "file.help": {
        "ru": (
            "📎 <b>Файлы</b>\n\n"
            "Пришли документ — я прочитаю его и помогу. Можно ответить на файл вопросом:\n"
            "• «сделай конспект»\n"
            "• «исправь ошибки»\n"
            "• «реши задания и оформи в PDF»\n"
            "• «переведи на английский и пришли DOCX»\n\n"
            "Можно ответить на готовый ответ «пришли в PDF» — пришлю его файлом.\n"
            "А можно попросить файл с нуля: «сделай PDF с планом урока», «создай .py файл с ботом».\n\n"
            "Отправь любой файл без подписи — верну его обратно без изменений.\n"
            "Ответь на файл «исправь ошибки» — верну исправленный файл в том же формате.\n\n"
            "<b>Читаю и правлю:</b> TXT, MD, CSV, JSON, DOCX, PDF, XLSX, PPTX (до {mb} МБ, PDF до {pages} страниц).\n"
            "<b>Создаю:</b> TXT, DOCX, PDF, CSV, XLSX, PPTX, PY, HTML, CSS, JS.\n\n"
            "Telegram отдаёт боту файлы до 20 МБ и принимает до 50 МБ — большие файлы сожми или разбей.\n"
            "Скан без текстового слоя не читается — пришли фото страницы."
        ),
        "uk": (
            "📎 <b>Файли</b>\n\n"
            "Надішли документ — я прочитаю його й допоможу. Можна відповісти на файл питанням:\n"
            "• «зроби конспект»\n"
            "• «виправ помилки»\n"
            "• «розв'яжи завдання й оформи в PDF»\n"
            "• «переклади англійською й надішли DOCX»\n\n"
            "Надішли будь-який файл без підпису — поверну його без змін.\n"
            "Дай відповідь на файл «виправ помилки» — поверну виправлений файл у тому самому форматі.\n\n"
            "Надішли будь-який файл без підпису — поверну його без змін.\n"
            "Дай відповідь на файл «виправ помилки» — поверну виправлений файл у тому самому форматі.\n\n"
            "<b>Читаю:</b> TXT, MD, CSV, JSON, DOCX, PDF, XLSX, PPTX (до {mb} МБ, PDF до {pages} сторінок).\n"
            "<b>Створюю:</b> TXT, DOCX, PDF, CSV, XLSX, PPTX, PY, HTML, CSS, JS.\n\n"
            "Скан без текстового шару не читається — надішли фото сторінки."
        ),
        "be": (
            "📎 <b>Файлы</b>\n\n"
            "Дашлі дакумент — я прачытаю яго і дапамагу. Можна адказаць на файл пытаннем:\n"
            "• «зрабі канспект»\n"
            "• «выпраў памылкі»\n"
            "• «развяжы заданні і аформі ў PDF»\n"
            "• «перакладзі на англійскую і дашлі DOCX»\n\n"
            "Дашлі любы файл без подпісу — вярну яго без змен.\n"
            "Адказь на файл «выпраў памылкі» — вярну выпраўлены файл у тым жа фармаце.\n\n"
            "Дашлі любы файл без подпісу — вярну яго без змен.\n"
            "Адказь на файл «выпраў памылкі» — вярну выпраўлены файл у тым жа фармаце.\n\n"
            "<b>Чытаю:</b> TXT, MD, CSV, JSON, DOCX, PDF, XLSX, PPTX (да {mb} МБ, PDF да {pages} старонак).\n"
            "<b>Ствараю:</b> TXT, DOCX, PDF, CSV, XLSX, PPTX, PY, HTML, CSS, JS.\n\n"
            "Скан без тэкставага слоя не чытаецца — дашлі фота старонкі."
        ),
        "en": (
            "📎 <b>Files</b>\n\n"
            "Send a document and I'll read it. You can also reply to a file with a request:\n"
            "• \"make a summary\"\n"
            "• \"fix the mistakes\"\n"
            "• \"solve the tasks and export to PDF\"\n"
            "• \"translate to English and send a DOCX\"\n\n"
            "You can also reply to a finished answer with \"send it as PDF\" — I'll attach it as a file.\n"
            "Or ask for a file from scratch: \"make a PDF with a lesson plan\", \"create a .py file with a bot\".\n\n"
            "Send any file with no caption — I'll send it back unchanged.\n"
            "Reply to a file with \"fix the mistakes\" — I'll send the fixed file in the same format.\n\n"
            "<b>I read:</b> TXT, MD, CSV, JSON, DOCX, PDF, XLSX, PPTX (up to {mb} MB, PDF up to {pages} pages).\n"
            "<b>I create:</b> TXT, DOCX, PDF, CSV, XLSX, PPTX, PY, HTML, CSS, JS.\n\n"
            "Scans without a text layer can't be read — send a photo of the page."
        ),
    },
    # ------------------------------------------------------------------ группы
    "group.privacy": {
        "ru": (
            "⚠️ <b>Включён приватный режим бота.</b> В группах Telegram не присылает ему "
            "обычные сообщения — только команды, реплаи и @упоминания. Поэтому «Газява, "
            "привет» может не срабатывать. Открой @BotFather → /setprivacy → выбери бота "
            "→ <b>Disable</b>. После этого бот увидит все сообщения в чате."
        ),
        "uk": (
            "⚠️ <b>Увімкнено приватний режим бота.</b> У групах Telegram не надсилає йому "
            "звичайні повідомлення — лише команди, реплаї та @згадки. Тому «Газява, "
            "привіт» може не спрацьовувати. Відкрий @BotFather → /setprivacy → обери бота "
            "→ <b>Disable</b>. Після цього бот бачитиме всі повідомлення в чаті."
        ),
        "be": (
            "⚠️ <b>Уключаны прыватны рэжым бота.</b> У групах Telegram не дасылае яму "
            "звычайныя паведамленні — толькі каманды, адказы і @згадкі. Таму «Газява, "
            "вітаю» можа не спрацоўваць. Адчыні @BotFather → /setprivacy → выберы бота "
            "→ <b>Disable</b>. Пасля гэтага бот бачыць усе паведамленні ў чаце."
        ),
        "en": (
            "⚠️ <b>The bot's privacy mode is on.</b> In groups Telegram only sends it "
            "commands, replies and @mentions — ordinary messages are hidden. That's why "
            "«Gazyava, hi» may not work. Open @BotFather → /setprivacy → pick the bot "
            "→ <b>Disable</b>. Then it will see every message in the chat."
        ),
    },
    "group.only_admins": {
        "ru": "🛡 Это только для админов чата.",
        "uk": "🛡 Це лише для адмінів чату.",
        "be": "🛡 Гэта толькі для адмінаў чату.",
        "en": "🛡 Chat admins only.",
    },
    "group.need_rights": {
        "ru": (
            "Мне не хватает прав администратора в этом чате: {rights}.\n"
            "Выдайте их боту: Управление группой → Администраторы → gazyavaGPT."
        ),
        "uk": (
            "Мені бракує прав адміністратора в цьому чаті: {rights}.\n"
            "Надайте їх боту: Керування групою → Адміністратори → gazyavaGPT."
        ),
        "be": (
            "Мне не хапае правоў адміністратара ў гэтым чаце: {rights}.\n"
            "Дайце іх боту: Кіраванне групай → Адміністратары → gazyavaGPT."
        ),
        "en": (
            "I am missing admin rights in this chat: {rights}.\n"
            "Grant them to the bot: Group management → Administrators → gazyavaGPT."
        ),
    },
    "group.need_reply": {
        "ru": "Ответь на сообщение нарушителя или укажи его ID.",
        "uk": "Дай відповідь на повідомлення порушника або вкажи його ID.",
        "be": "Адказь на паведамленне парушальніка або ўкажы яго ID.",
        "en": "Reply to the offender's message or give their ID.",
    },
    "group.no_username": {
        "ru": "Не могу найти по @username. Ответь на сообщение участника или укажи его числовой ID.",
        "uk": "Не можу знайти за @username. Дай відповідь на повідомлення учасника або вкажи його числовий ID.",
        "be": "Не магу знайсці па @username. Адказь на паведамленне ўдзельніка або ўкажы яго лікавы ID.",
        "en": "I can't look up @username. Reply to the member's message or give their numeric ID.",
    },
    "group.no_target": {
        "ru": "Не нашёл такого участника. Ответь на его сообщение.",
        "uk": "Не знайшов такого учасника. Дай відповідь на його повідомлення.",
        "be": "Не знайшоў такога ўдзельніка. Адказь на яго паведамленне.",
        "en": "Couldn't find that member. Reply to their message.",
    },
    "group.done_mute": {
        "ru": "🔇 {name} замучен на {minutes} мин.",
        "uk": "🔇 {name} замучено на {minutes} хв.",
        "be": "🔇 {name} замучаны на {minutes} хв.",
        "en": "🔇 {name} is muted for {minutes} min.",
    },
    "group.muted": {
        "ru": (
            "🔇 <b>{name}</b> — мут на {duration}.\n"
            "Сообщения удаляются, писать нельзя до конца срока."
        ),
        "uk": (
            "🔇 <b>{name}</b> — мут на {duration}.\n"
            "Повідомлення видаляються, писати не можна до кінця строку."
        ),
        "be": (
            "🔇 <b>{name}</b> — мут на {duration}.\n"
            "Паведамленні выдаляюцца, пісаць нельга да канца тэрміну."
        ),
        "en": (
            "🔇 <b>{name}</b> is muted for {duration}.\n"
            "Their messages are deleted and they can't post until it ends."
        ),
    },
    "group.muted_reason": {
        "ru": "\nПричина: {reason}",
        "uk": "\nПричина: {reason}",
        "be": "\nПрычына: {reason}",
        "en": "\nReason: {reason}",
    },
    "group.with_reason": {
        "ru": "\nПричина: {reason}",
        "uk": "\nПричина: {reason}",
        "be": "\nПрычына: {reason}",
        "en": "\nReason: {reason}",
    },
    "group.done_unmute": {
        "ru": "🔊 {name} размучен.",
        "uk": "🔊 {name} розмучено.",
        "be": "🔊 {name} размучаны.",
        "en": "🔊 {name} is unmuted.",
    },
    "group.done_kick": {
        "ru": "👋 {name} исключён из чата.",
        "uk": "👋 {name} виключено з чату.",
        "be": "👋 {name} выключаны з чату.",
        "en": "👋 {name} was kicked.",
    },
    "group.done_ban": {
        "ru": "🚫 {name} заблокирован: больше не сможет войти.",
        "uk": "🚫 {name} заблоковано: більше не зможе увійти.",
        "be": "🚫 {name} заблакаваны: больш не зможа ўвайсці.",
        "en": "🚫 {name} was banned: they can't rejoin.",
    },
    "group.done_unban": {
        "ru": "✅ {name} разблокирован.",
        "uk": "✅ {name} розблоковано.",
        "be": "✅ {name} разблакаваны.",
        "en": "✅ {name} was unbanned.",
    },
    "group.done_promote": {
        "ru": "🛡 {name} теперь админ чата.",
        "uk": "🛡 {name} тепер адмін чату.",
        "be": "🛡 {name} цяпер адмін чату.",
        "en": "🛡 {name} is now a chat admin.",
    },
    "group.done_demote": {
        "ru": "👤 {name} больше не админ.",
        "uk": "👤 {name} більше не адмін.",
        "be": "👤 {name} больш не адмін.",
        "en": "👤 {name} is no longer an admin.",
    },
    "group.failed": {
        "ru": "Не получилось выполнить действие. Проверьте права бота и повторите.",
        "uk": "Не вдалося виконати дію. Перевірте права бота та повторіть.",
        "be": "Не атрымалася выканаць дзеянне. Праверце правы бота і паўтарыце.",
        "en": "Could not complete the action. Check the bot rights and try again.",
    },
    "group.target_channel": {
        "ru": (
            "Это канал или анонимный админ, а не участник. "
            "Ответьте на сообщение самого пользователя."
        ),
        "uk": (
            "Це канал або анонімний адмін, а не учасник. "
            "Дайте відповідь на повідомлення самого користувача."
        ),
        "be": (
            "Гэта канал або ананімны адмін, а не ўдзельнік. "
            "Адкажыце на паведамленне самога карыстальніка."
        ),
        "en": (
            "That is a channel or an anonymous admin, not a member. "
            "Reply to the user's own message."
        ),
    },
    "group.target_not_found": {
        "ru": "Не нашёл этого участника в чате. Пусть напишет сообщение, и повторите команду.",
        "uk": "Не знайшов цього учасника в чаті. Хай напише повідомлення, і повторіть команду.",
        "be": "Не знайшоў гэтага ўдзельніка ў чаце. Хай напіша паведамленне, і паўтарыце каманду.",
        "en": "I could not find that member in the chat. Ask them to send a message and retry.",
    },
    "group.already_admin": {
        "ru": "Этот участник уже администратор чата.",
        "uk": "Цей учасник уже адміністратор чату.",
        "be": "Гэты ўдзельнік ужо адміністратар чата.",
        "en": "That member is already a chat admin.",
    },
    "group.owner_immutable": {
        "ru": "Владельца чата нельзя назначать или снимать.",
        "uk": "Власника чату не можна призначати або знімати.",
        "be": "Уладальніка чата нельга прызначаць або здымаць.",
        "en": "The chat owner cannot be promoted or demoted.",
    },
    "group.panel": {
        "ru": "🛡 <b>Управление чатом</b>\n\nРеплай на сообщение (или ID):\n/kick причина — исключить\n/ban причина — заблокировать\n/mute 1час причина — мут: писать нельзя, сообщения удаляются\n/mute 30 — мут на 30 минут\n/unmute — снять мут\n/warn причина — предупреждение\n/promote — дать админку\n/demote — снять админку\n/del — удалить сообщение\n/purge 20 — удалить последние сообщения\n\nМожно по-русски и без слэша: реплай + «кик», «мут 10м», «варн», «бан», «удалить». Со слэшем тоже работает: /кик, /мут, /варн.\n\nСроки: 30с, 15мин, 1час, 2ч30м, 1день, 7д. Антифлуд работает автоматически. Фильтры мата и ссылок: /antimat on|off, /links on|off — или скажи «Газява, разреши ссылки», «Газява, отключи мат», «Газява, статус».",
        "uk": "🛡 <b>Керування чатом</b>\n\nРеплай на повідомлення (або ID):\n/kick причина — виключити\n/ban причина — заблокувати\n/mute 1час причина — мут: писати не можна, повідомлення видаляються\n/mute 30 — мут на 30 хвилин\n/unmute — зняти мут\n/warn причина — попередження\n/promote — дати адмінку\n/demote — зняти адмінку\n/del — видалити повідомлення\n/purge 20 — видалити останні повідомлення\n\nМожна російською і без слеша: реплай + «кик», «мут 10м», «варн», «бан», «удалить». Зі слешем теж працює: /кик, /мут, /варн.\n\nСтроки: 30с, 15хв, 1год, 2г30хв, 1день, 7д. Антифлуд працює автоматично. Фільтри мату і посилань: /antimat on|off, /links on|off — або скажи «Газява, дозволь посилання», «Газява, вимкни мат», «Газява, статус».",
        "be": "🛡 <b>Кіраванне чатам</b>\n\nРэплай на паведамленне (або ID):\n/kick прычына — выключыць\n/ban прычына — заблакаваць\n/mute 1час прычына — мут: пісаць нельга, паведамленні выдаляюцца\n/mute 30 — мут на 30 хвілін\n/unmute — зняць мут\n/warn прычына — папярэджанне\n/promote — даць адмінку\n/demote — зняць адмінку\n/del — выдаліць паведамленне\n/purge 20 — выдаліць апошнія паведамленні\n\nМожна па-руску і без слэша: рэплай + «кик», «мут 10м», «варн», «бан», «удалить». З слэшам таксама працуе: /кик, /мут, /варн.\n\nТэрміны: 30с, 15хв, 1гадз, 2г30хв, 1дзень, 7д. Антыфлуд працуе аўтаматычна. Фільтры мату і спасылак: /antimat on|off, /links on|off — або скажы «Газява, дазвол спасылкі», «Газява, выключы мат», «Газява, статус».",
        "en": "🛡 <b>Chat management</b>\n\nReply to a message (or use an ID):\n/kick reason — remove\n/ban reason — block\n/mute 1h reason — mute: can't post, messages are deleted\n/mute 30 — mute for 30 minutes\n/unmute — unmute\n/warn reason — warning\n/promote — make admin\n/demote — remove admin\n/del — delete the message\n/purge 20 — delete recent messages\n\nRussian shortcuts work too, with or without a slash: reply and write «кик», «мут 10м», «варн», «бан», «удалить» (or /кик, /мут, /варн).\n\nDurations: 30s, 15min, 1h, 2h30m, 1d, 7d. Anti-flood runs automatically. Profanity and link filters: /antimat on|off, /links on|off — or say «Gazyava, allow links», «Gazyava, turn off swearing filter», «Gazyava, status».",
    },
    "group.flood": {
        "ru": "🔇 {name}, слишком много сообщений подряд. Мут на {minutes} мин.",
        "uk": "🔇 {name}, занадто багато повідомлень підряд. Мут на {minutes} хв.",
        "be": "🔇 {name}, занадта шмат паведамленняў запар. Мут на {minutes} хв.",
        "en": "🔇 {name}, too many messages in a row. Muted for {minutes} min.",
    },
    "group.flood_nomute": {
        "ru": "🔇 {name}, слишком много сообщений подряд.",
        "uk": "🔇 {name}, занадто багато повідомлень підряд.",
        "be": "🔇 {name}, занадта шмат паведамленняў запар.",
        "en": "🔇 {name}, too many messages in a row.",
    },
    "group.spam_deleted": {
        "ru": "🧹 Удалено сообщение от {name}: {reason}",
        "uk": "🧹 Видалено повідомлення від {name}: {reason}",
        "be": "🧹 Выдалена паведамленне ад {name}: {reason}",
        "en": "🧹 Deleted a message from {name}: {reason}",
    },
    "group.reason_links": {"ru": "ссылки", "uk": "посилання", "be": "спасылкі", "en": "links"},
    "group.reason_mentions": {"ru": "массовые упоминания", "uk": "масові згадки", "be": "масавыя згадкі", "en": "mass mentions"},
    "group.reason_duplicate": {"ru": "повтор", "uk": "повтор", "be": "паўтор", "en": "duplicate"},
    "group.reason_caps": {"ru": "капс", "uk": "капс", "be": "капс", "en": "ALL CAPS"},
    "group.reason_mat": {
        "ru": "мат и оскорбления",
        "uk": "мат і образи",
        "be": "мат і абразы",
        "en": "profanity",
    },
    "captcha.text": {
        "ru": "👋 {name}, подтверди, что ты человек — нажми кнопку ниже. На это есть {minutes} мин.",
        "uk": "👋 {name}, підтвердь, що ти людина — натисни кнопку нижче. На це є {minutes} хв.",
        "be": "👋 {name}, пацвердзі, што ты чалавек — націсні кнопку ніжэй. На гэта ёсць {minutes} хв.",
        "en": "👋 {name}, confirm you're human — tap the button below. You have {minutes} min.",
    },
    "captcha.button": {
        "ru": "✅ Я человек",
        "uk": "✅ Я людина",
        "be": "✅ Я чалавек",
        "en": "✅ I'm human",
    },
    "captcha.ok": {
        "ru": "✅ {name}, проверка пройдена. Добро пожаловать!",
        "uk": "✅ {name}, перевірку пройдено. Ласкаво просимо!",
        "be": "✅ {name}, праверка пройдзена. Сардэчна запрашаем!",
        "en": "✅ {name}, you're verified. Welcome!",
    },
    "captcha.ok_short": {"ru": "Готово", "uk": "Готово", "be": "Гатова", "en": "Done"},
    "captcha.not_yours": {
        "ru": "Эта кнопка не для тебя.",
        "uk": "Ця кнопка не для тебе.",
        "be": "Гэтая кнопка не для цябе.",
        "en": "This button isn't for you.",
    },
    "captcha.already": {
        "ru": "Проверка уже неактивна — возможно, ты её прошёл.",
        "uk": "Перевірка вже неактивна — можливо, ти її пройшов.",
        "be": "Праверка ўжо неактыўная — магчыма, ты яе прайшоў.",
        "en": "This check is no longer active — you may have passed it.",
    },
    "captcha.private": {
        "ru": "Капча работает только в группах.",
        "uk": "Капча працює лише в групах.",
        "be": "Капча працуе толькі ў групах.",
        "en": "Captcha works in groups only.",
    },
    "captcha.admin_only": {
        "ru": "Настраивать капчу может только админ чата.",
        "uk": "Налаштовувати капчу може лише адмін чату.",
        "be": "Наладжваць капчу можа толькі адмін чату.",
        "en": "Only chat admins can configure the captcha.",
    },
    "captcha.enabled": {
        "ru": "✅ Капча включена: у новичков {minutes} мин на проверку.",
        "uk": "✅ Капча ввімкнена: у новачків {minutes} хв на перевірку.",
        "be": "✅ Капча ўключана: у навачкоў {minutes} хв на праверку.",
        "en": "✅ Captcha is on: newcomers have {minutes} min to verify.",
    },
    "captcha.disabled": {
        "ru": "🚫 Капча выключена.",
        "uk": "🚫 Капчу вимкнено.",
        "be": "🚫 Капча выключана.",
        "en": "🚫 Captcha is off.",
    },
    "captcha.status": {
        "ru": "🛡 Капча: {state}\n\n/captcha on — включить, /captcha off — выключить.",
        "uk": "🛡 Капча: {state}\n\n/captcha on — увімкнути, /captcha off — вимкнути.",
        "be": "🛡 Капча: {state}\n\n/captcha on — уключыць, /captcha off — выключыць.",
        "en": "🛡 Captcha: {state}\n\n/captcha on — enable, /captcha off — disable.",
    },
    "captcha.state_on": {
        "ru": "включена, {minutes} мин на проверку",
        "uk": "увімкнена, {minutes} хв на перевірку",
        "be": "уключана, {minutes} хв на праверку",
        "en": "on, {minutes} min to verify",
    },
    "captcha.state_off": {"ru": "выключена", "uk": "вимкнена", "be": "выключана", "en": "off"},
    "captcha.timeout": {
        "ru": "⏰ Участник не прошёл проверку и удалён из чата.",
        "uk": "⏰ Учасник не пройшов перевірку й видалений з чату.",
        "be": "⏰ Удзельнік не прайшоў праверку і выдалены з чату.",
        "en": "⏰ A member failed the check and was removed.",
    },
    "antimat.status": {
        "ru": "🤬 Антимат: {state}\n\n/antimat on — включить, /antimat off — выключить.",
        "uk": "🤬 Антимат: {state}\n\n/antimat on — увімкнути, /antimat off — вимкнути.",
        "be": "🤬 Антымат: {state}\n\n/antimat on — уключыць, /antimat off — выключыць.",
        "en": "🤬 Profanity filter: {state}\n\n/antimat on — enable, /antimat off — disable.",
    },
    "antimat.state_on": {"ru": "включён", "uk": "увімкнено", "be": "уключаны", "en": "on"},
    "antimat.state_off": {"ru": "выключен", "uk": "вимкнено", "be": "выключаны", "en": "off"},
    "antimat.enabled": {
        "ru": "✅ Антимат включён: ругань удаляется, за повторы — мут.",
        "uk": "✅ Антимат увімкнено: лайка видаляється, за повтори — мут.",
        "be": "✅ Антымат уключаны: лаянка выдаляецца, за паўторы — мут.",
        "en": "✅ Profanity filter is on: swearing is deleted, repeats get a mute.",
    },
    "antimat.disabled": {
        "ru": "🚫 Антимат выключен в этом чате.",
        "uk": "🚫 Антимат вимкнено в цьому чаті.",
        "be": "🚫 Антымат выключаны ў гэтым чаце.",
        "en": "🚫 Profanity filter is off in this chat.",
    },
    "antimat.private": {
        "ru": "Антимат настраивается в группе.",
        "uk": "Антимат налаштовується в групі.",
        "be": "Антымат наладжваецца ў групе.",
        "en": "The profanity filter is configured in a group.",
    },
    "antimat.admin_only": {
        "ru": "Настраивать антимат может только админ чата.",
        "uk": "Налаштовувати антимат може лише адмін чату.",
        "be": "Наладжваць антымат можа толькі адмін чату.",
        "en": "Only chat admins can configure the profanity filter.",
    },
    "chatset.private": {
        "ru": "⚙️ Настройки чата меняются в группе. Добавь меня в чат и дай права админа.",
        "uk": "⚙️ Налаштування чату змінюються в групі. Додай мене в чат і дай права адміна.",
        "be": "⚙️ Налады чату змяняюцца ў групе. Дадай мяне ў чат і дай правы адміна.",
        "en": "⚙️ Chat settings can only be changed in a group. Add me there and make me an admin.",
    },
    "chatset.admin_only": {
        "ru": "⚙️ Менять настройки чата может только админ чата.",
        "uk": "⚙️ Змінювати налаштування чату може лише адмін чату.",
        "be": "⚙️ Змяняць налады чату можа толькі адмін чату.",
        "en": "⚙️ Only chat admins can change chat settings.",
    },
    "chatset.label.mat": {
        "ru": "мат",
        "uk": "мат",
        "be": "мат",
        "en": "swearing",
    },
    "chatset.label.links": {
        "ru": "ссылки",
        "uk": "посилання",
        "be": "спасылкі",
        "en": "links",
    },
    "chatset.mat.allowed": {
        "ru": "✅ Мат разрешён: фильтр выключен в этом чате.",
        "uk": "✅ Мат дозволено: фільтр вимкнено в цьому чаті.",
        "be": "✅ Мат дазволены: фільтр выключаны ў гэтым чаце.",
        "en": "✅ Swearing is allowed: the filter is off in this chat.",
    },
    "chatset.mat.blocked": {
        "ru": "🚫 Мат запрещён: фильтр включён в этом чате.",
        "uk": "🚫 Мат заборонено: фільтр увімкнено в цьому чаті.",
        "be": "🚫 Мат забаронены: фільтр уключаны ў гэтым чаце.",
        "en": "🚫 Swearing is blocked: the filter is on in this chat.",
    },
    "chatset.links.allowed": {
        "ru": "✅ Ссылки разрешены: фильтр выключен в этом чате.",
        "uk": "✅ Посилання дозволено: фільтр вимкнено в цьому чаті.",
        "be": "✅ Спасылкі дазволены: фільтр выключаны ў гэтым чаце.",
        "en": "✅ Links are allowed: the filter is off in this chat.",
    },
    "chatset.links.blocked": {
        "ru": "🚫 Ссылки запрещены: фильтр включён в этом чате.",
        "uk": "🚫 Посилання заборонено: фільтр увімкнено в цьому чаті.",
        "be": "🚫 Спасылкі забаронены: фільтр уключаны ў гэтым чаце.",
        "en": "🚫 Links are blocked: the filter is on in this chat.",
    },
    "chatset.reset": {
        "ru": "↩️ Настройки чата сброшены — снова как в общих настройках бота.",
        "uk": "↩️ Налаштування чату скинуто — знову як у загальних налаштуваннях бота.",
        "be": "↩️ Налады чату скінуты — зноў як у агульных наладах бота.",
        "en": "↩️ Chat settings reset — back to the bot's global settings.",
    },
    "chatset.status": {
        "ru": (
            "⚙️ <b>Настройки чата</b>\n"
            "🤬 {mat}: <b>{mat_state}</b>\n"
            "🔗 {links}: <b>{links_state}</b>\n\n"
            "Скажи: «Газява, разреши ссылки», «Газява, запрети мат» или «Газява, сброс»."
        ),
        "uk": (
            "⚙️ <b>Налаштування чату</b>\n"
            "🤬 {mat}: <b>{mat_state}</b>\n"
            "🔗 {links}: <b>{links_state}</b>\n\n"
            "Скажи: «Газява, дозволь посилання», «Газява, заборонь мат» або «Газява, скинь»."
        ),
        "be": (
            "⚙️ <b>Налады чату</b>\n"
            "🤬 {mat}: <b>{mat_state}</b>\n"
            "🔗 {links}: <b>{links_state}</b>\n\n"
            "Скажы: «Газява, дазвол спасылкі», «Газява, забарані мат» або «Газява, скід»."
        ),
        "en": (
            "⚙️ <b>Chat settings</b>\n"
            "🤬 {mat}: <b>{mat_state}</b>\n"
            "🔗 {links}: <b>{links_state}</b>\n\n"
            "Say: «Gazyava, allow links», «Gazyava, forbid swearing» or «Gazyava, reset»."
        ),
    },
    "chatset.one": {
        "ru": "⚙️ {label}: <b>{state}</b>.\n\nМожно сказать «Газява, статус» — покажу все настройки.",
        "uk": "⚙️ {label}: <b>{state}</b>.\n\nМожна сказати «Газява, статус» — покажу всі налаштування.",
        "be": "⚙️ {label}: <b>{state}</b>.\n\nМожна сказаць «Газява, статус» — пакажу ўсе налады.",
        "en": "⚙️ {label}: <b>{state}</b>.\n\nSay «Gazyava, status» to see all settings.",
    },
    "raid.private": {
        "ru": "Анти-рейд настраивается в группе.",
        "uk": "Анти-рейд налаштовується в групі.",
        "be": "Анты-рэйд наладжваецца ў групе.",
        "en": "Anti-raid is configured in a group.",
    },
    "raid.admin_only": {
        "ru": "Управлять анти-рейдом может только админ чата.",
        "uk": "Керувати анти-рейдом може лише адмін чату.",
        "be": "Кіраваць анты-рэйдам можа толькі адмін чату.",
        "en": "Only chat admins can control anti-raid.",
    },
    "raid.status_off": {
        "ru": "🛡 <b>Анти-рейд</b>: чат открыт.\nПорог: {threshold} входов за {window} с, блокировка на {minutes} мин.\n<code>/raid on</code> — закрыть сейчас.",
        "uk": "🛡 <b>Анти-рейд</b>: чат відкритий.\nПоріг: {threshold} входів за {window} с, блокування на {minutes} хв.\n<code>/raid on</code> — закрити зараз.",
        "be": "🛡 <b>Анты-рэйд</b>: чат адкрыты.\nПарог: {threshold} уваходаў за {window} с, блакаванне на {minutes} хв.\n<code>/raid on</code> — зачыніць зараз.",
        "en": "🛡 <b>Anti-raid</b>: the chat is open.\nTrigger: {threshold} joins in {window}s, lock for {minutes} min.\n<code>/raid on</code> — lock now.",
    },
    "raid.status_on": {
        "ru": "🛡 <b>Анти-рейд</b>: чат закрыт, осталось ~{minutes} мин.\n<code>/raid off</code> — открыть сейчас.",
        "uk": "🛡 <b>Анти-рейд</b>: чат закритий, лишилося ~{minutes} хв.\n<code>/raid off</code> — відкрити зараз.",
        "be": "🛡 <b>Анты-рэйд</b>: чат зачынены, засталося ~{minutes} хв.\n<code>/raid off</code> — адкрыць зараз.",
        "en": "🛡 <b>Anti-raid</b>: the chat is locked, ~{minutes} min left.\n<code>/raid off</code> — unlock now.",
    },
    "raid.enabled": {
        "ru": "🛡 Чат закрыт на {minutes} мин: новые участники удаляются, писать может только администрация.",
        "uk": "🛡 Чат закрито на {minutes} хв: нові учасники видаляються, писати може лише адміністрація.",
        "be": "🛡 Чат зачынены на {minutes} хв: новыя ўдзельнікі выдаляюцца, пісаць можа толькі адміністрацыя.",
        "en": "🛡 Chat locked for {minutes} min: new members are removed, only admins can write.",
    },
    "raid.disabled": {
        "ru": "🔓 Анти-рейд снят: чат снова открыт.",
        "uk": "🔓 Анти-рейд знято: чат знову відкритий.",
        "be": "🔓 Анты-рэйд зняты: чат зноў адкрыты.",
        "en": "🔓 Anti-raid lifted: the chat is open again.",
    },
    "raid.locked_chat": {
        "ru": "🛡 Слишком много входов подряд. Чат временно закрыт на {minutes} мин, писать может только администрация.",
        "uk": "🛡 Занадто багато входів поспіль. Чат тимчасово закрито на {minutes} хв, писати може лише адміністрація.",
        "be": "🛡 Занадта шмат уваходаў запар. Чат часова зачынены на {minutes} хв, пісаць можа толькі адміністрацыя.",
        "en": "🛡 Too many joins in a row. The chat is locked for {minutes} min; only admins can write.",
    },
    "raid.unlocked_chat": {
        "ru": "🔓 Чат снова открыт.",
        "uk": "🔓 Чат знову відкритий.",
        "be": "🔓 Чат зноў адкрыты.",
        "en": "🔓 The chat is open again.",
    },
    "raid.failed": {
        "ru": "⚠️ Не смог закрыть чат: дай боту право «Ограничивать участников».",
        "uk": "⚠️ Не зміг закрити чат: дай боту право «Обмежувати учасників».",
        "be": "⚠️ Не змог зачыніць чат: дай боту права «Абмяжоўваць удзельнікаў».",
        "en": "⚠️ Couldn't lock the chat: grant the bot the “Restrict members” right.",
    },
    "group.reason_forward": {"ru": "пересланное сообщение", "uk": "переслане повідомлення", "be": "перасланае паведамленне", "en": "forwarded message"},
    "group.reason_bot": {"ru": "бот в чате", "uk": "бот у чаті", "be": "бот у чаце", "en": "a bot in the chat"},
    # ------------------------------------------------------------------ инструменты
    "tools.help": {
        "ru": (
            "🧰 <b>Инструменты</b>\n\n"
            "🧮 <code>/calc 2+2*2</code> — калькулятор\n"
            "🎲 <code>/random 1 100</code> или <code>/random да|нет</code>\n"
            "🪙 <code>/coin</code> — орёл или решка\n"
            "🎲 <code>/dice 20</code> — кубик\n"
            "🔐 <code>/password 20</code> — пароль (в личке)\n"
            "🆔 <code>/uuid 3</code> — UUID\n"
            "🔒 <code>/hash md5 текст</code> — MD5, SHA-1, SHA-256 или SHA-512\n"
            "🔁 <code>/base64 encode текст</code> · <code>/base64 decode ...</code>\n"
            "🔢 <code>/base ff hex</code> — системы счисления\n"
            "🔄 <code>/convert 10 km mi</code> — единицы измерения\n"
            "📅 <code>/date 1700000000</code> — дата и Unix-время\n"
            "🎨 <code>/color #FF8800</code> — цвет, RGB и HSL\n"
            "🧾 <code>/qr текст</code> — QR-код\n"
            "🔗 <code>/url encode текст</code> — URL-кодирование\n"
            "📊 <code>/count текст</code> — символы, слова, строки\n"
            "🪪 <code>/id</code> — ID пользователя и чата\n"
            "🏓 <code>/ping</code> — задержка ответа\n"
            "🕒 <code>/time</code> — время UTC и МСК\n"
            "📝 <code>/todo add купить хлеб</code> — дела (в личке)\n"
            "📈 <code>/stats</code> — моя статистика (в личке)\n\n"
            "<b>Полезное</b>\n"
            "⏰ <code>/remind 10м текст</code> — напоминание\n"
            "⏳ <code>/timer 10м</code> — таймер (без аргумента 25 минут)\n"
            "📊 <code>/poll Вопрос | A | B</code> — опрос\n"
            "🃏 <code>/card add Вопрос | Ответ</code> — карточки для запоминания\n\n"
            "<b>Учёба и ИИ</b>\n"
            "🌍 <code>/translate en текст</code> — перевод\n"
            "✂️ <code>/summary текст</code> — краткий пересказ\n"
            "💡 <code>/explain текст</code> — объяснить просто\n"
            "❓ <code>/quiz тема</code> — тест из 5 вопросов\n"
            "✍️ <code>/rewrite текст</code> — переписать яснее\n"
            "🔎 <code>/proofread текст</code> — проверить ошибки\n"
            "📧 <code>/email описание</code> — составить письмо\n"
            "🗓 <code>/plan цель</code> — пошаговый план\n"
            "💡 <code>/ideas тема</code> — 10 идей\n"
            "🧭 <code>/outline тема</code> — структура текста\n\n"
            "<i>Утилиты запросы не тратят; ИИ-команды тратят один запрос и работают в группах.</i>"
        ),
        "uk": (
            "🧰 <b>Інструменти</b>\n\n"
            "🧮 <code>/calc 2+2*2</code> — калькулятор\n"
            "🎲 <code>/random 1 100</code> або <code>/random так|ні</code>\n"
            "🪙 <code>/coin</code> — орел чи решка\n"
            "🎲 <code>/dice 20</code> — кубик\n"
            "🔐 <code>/password 20</code> — пароль (в особистих)\n"
            "🆔 <code>/uuid 3</code> — UUID\n"
            "🔒 <code>/hash md5 текст</code> — MD5, SHA-1, SHA-256 або SHA-512\n"
            "🔁 <code>/base64 encode текст</code> · <code>/base64 decode ...</code>\n"
            "🔢 <code>/base ff hex</code> — системи числення\n"
            "🔄 <code>/convert 10 km mi</code> — одиниці виміру\n"
            "📅 <code>/date 1700000000</code> — дата й Unix-час\n"
            "🎨 <code>/color #FF8800</code> — колір, RGB і HSL\n"
            "🧾 <code>/qr текст</code> — QR-код\n"
            "🔗 <code>/url encode текст</code> — URL-кодування\n"
            "📊 <code>/count текст</code> — символи, слова, рядки\n"
            "🪪 <code>/id</code> — ID користувача й чату\n"
            "🏓 <code>/ping</code> — затримка відповіді\n"
            "🕒 <code>/time</code> — час UTC і за Києвом\n"
            "📝 <code>/todo add купити хліб</code> — справи (в особистих)\n"
            "📈 <code>/stats</code> — моя статистика (в особистих)\n\n"
            "<b>Корисне</b>\n"
            "⏰ <code>/remind 10х текст</code> — нагадування\n"
            "⏳ <code>/timer 10х</code> — таймер (без аргументу 25 хвилин)\n"
            "📊 <code>/poll Питання | A | B</code> — опитування\n"
            "🃏 <code>/card add Питання | Відповідь</code> — картки для запам'ятовування\n\n"
            "<b>Навчання та ШІ</b>\n"
            "🌍 <code>/translate en текст</code> — переклад\n"
            "✂️ <code>/summary текст</code> — короткий переказ\n"
            "💡 <code>/explain текст</code> — пояснити просто\n"
            "❓ <code>/quiz тема</code> — тест із 5 питань\n"
            "✍️ <code>/rewrite текст</code> — переписати ясніше\n"
            "🔎 <code>/proofread текст</code> — перевірити помилки\n"
            "📧 <code>/email опис</code> — скласти лист\n"
            "🗓 <code>/plan мета</code> — покроковий план\n"
            "💡 <code>/ideas тема</code> — 10 ідей\n"
            "🧭 <code>/outline тема</code> — структура тексту\n\n"
            "<i>Утиліти не витрачають запити; ШІ-команди витрачають один запит і працюють у групах.</i>"
        ),
        "be": (
            "🧰 <b>Інструменты</b>\n\n"
            "🧮 <code>/calc 2+2*2</code> — калькулятар\n"
            "🎲 <code>/random 1 100</code> або <code>/random так|не</code>\n"
            "🪙 <code>/coin</code> — арол або рэшка\n"
            "🎲 <code>/dice 20</code> — кубік\n"
            "🔐 <code>/password 20</code> — пароль (у асабістых)\n"
            "🆔 <code>/uuid 3</code> — UUID\n"
            "🔒 <code>/hash md5 тэкст</code> — MD5, SHA-1, SHA-256 або SHA-512\n"
            "🔁 <code>/base64 encode тэкст</code> · <code>/base64 decode ...</code>\n"
            "🔢 <code>/base ff hex</code> — сістэмы злічэння\n"
            "🔄 <code>/convert 10 km mi</code> — адзінкі вымярэння\n"
            "📅 <code>/date 1700000000</code> — дата і Unix-час\n"
            "🎨 <code>/color #FF8800</code> — колер, RGB і HSL\n"
            "🧾 <code>/qr тэкст</code> — QR-код\n"
            "🔗 <code>/url encode тэкст</code> — URL-кадаванне\n"
            "📊 <code>/count тэкст</code> — сімвалы, словы, радкі\n"
            "🪪 <code>/id</code> — ID карыстальніка і чата\n"
            "🏓 <code>/ping</code> — затрымка адказу\n"
            "🕒 <code>/time</code> — час UTC і па Мінску\n"
            "📝 <code>/todo add купіць хлеб</code> — справы (у асабістых)\n"
            "📈 <code>/stats</code> — мая статыстыка (у асабістых)\n\n"
            "<b>Карыснае</b>\n"
            "⏰ <code>/remind 10х тэкст</code> — напамін\n"
            "⏳ <code>/timer 10х</code> — таймер (без аргументу 25 хвілін)\n"
            "📊 <code>/poll Пытанне | A | B</code> — апытанне\n"
            "🃏 <code>/card add Пытанне | Адказ</code> — карткі для запамінання\n\n"
            "<b>Вучоба і ІІ</b>\n"
            "🌍 <code>/translate en тэкст</code> — пераклад\n"
            "✂️ <code>/summary тэкст</code> — кароткі пераказ\n"
            "💡 <code>/explain тэкст</code> — патлумачыць проста\n"
            "❓ <code>/quiz тэма</code> — тэст з 5 пытанняў\n"
            "✍️ <code>/rewrite тэкст</code> — перапісаць ясней\n"
            "🔎 <code>/proofread тэкст</code> — праверыць памылкі\n"
            "📧 <code>/email апісанне</code> — скласці ліст\n"
            "🗓 <code>/plan мэта</code> — пакрокавы план\n"
            "💡 <code>/ideas тэма</code> — 10 ідэй\n"
            "🧭 <code>/outline тэма</code> — структура тэксту\n\n"
            "<i>Утыліты не марнуюць запыты; ІІ-каманды марнуюць адзін запыт і працуюць у групах.</i>"
        ),
        "en": (
            "🧰 <b>Tools</b>\n\n"
            "🧮 <code>/calc 2+2*2</code> — calculator\n"
            "🎲 <code>/random 1 100</code> or <code>/random yes|no</code>\n"
            "🪙 <code>/coin</code> — heads or tails\n"
            "🎲 <code>/dice 20</code> — dice roll\n"
            "🔐 <code>/password 20</code> — password (private)\n"
            "🆔 <code>/uuid 3</code> — UUIDs\n"
            "🔒 <code>/hash md5 text</code> — MD5, SHA-1, SHA-256 or SHA-512\n"
            "🔁 <code>/base64 encode text</code> · <code>/base64 decode ...</code>\n"
            "🔢 <code>/base ff hex</code> — number bases\n"
            "🔄 <code>/convert 10 km mi</code> — unit conversion\n"
            "📅 <code>/date 1700000000</code> — dates and Unix time\n"
            "🎨 <code>/color #FF8800</code> — color, RGB and HSL\n"
            "🧾 <code>/qr text</code> — QR code\n"
            "🔗 <code>/url encode text</code> — URL encoding\n"
            "📊 <code>/count text</code> — chars, words, lines\n"
            "🪪 <code>/id</code> — user and chat IDs\n"
            "🏓 <code>/ping</code> — response latency\n"
            "🕒 <code>/time</code> — UTC and Moscow time\n"
            "📝 <code>/todo add buy bread</code> — to-do list (private)\n"
            "📈 <code>/stats</code> — my stats (private)\n\n"
            "<b>Useful</b>\n"
            "⏰ <code>/remind 10m text</code> — reminder\n"
            "⏳ <code>/timer 10m</code> — timer (25 minutes with no argument)\n"
            "📊 <code>/poll Question | A | B</code> — poll\n"
            "🃏 <code>/card add Question | Answer</code> — flashcards\n\n"
            "<b>Study and AI</b>\n"
            "🌍 <code>/translate en text</code> — translation\n"
            "✂️ <code>/summary text</code> — short summary\n"
            "💡 <code>/explain text</code> — explain simply\n"
            "❓ <code>/quiz topic</code> — a 5-question quiz\n"
            "✍️ <code>/rewrite text</code> — rewrite clearer\n"
            "🔎 <code>/proofread text</code> — check errors\n"
            "📧 <code>/email brief</code> — draft an email\n"
            "🗓 <code>/plan goal</code> — step-by-step plan\n"
            "💡 <code>/ideas topic</code> — 10 ideas\n"
            "🧭 <code>/outline topic</code> — text structure\n\n"
            "<i>Tools are free; AI commands spend one request and work in groups.</i>"
        ),
    },
    "calc.help": {
        "ru": "🧮 Напиши выражение: <code>/calc 2+2*2</code> или <code>/calc sqrt(16)+5</code>.",
        "uk": "🧮 Напиши вираз: <code>/calc 2+2*2</code> або <code>/calc sqrt(16)+5</code>.",
        "be": "🧮 Напішы выраз: <code>/calc 2+2*2</code> або <code>/calc sqrt(16)+5</code>.",
        "en": "🧮 Send an expression: <code>/calc 2+2*2</code> or <code>/calc sqrt(16)+5</code>.",
    },
    "calc.error": {
        "ru": "🧮 Не смог посчитать. Проверь запись, например: <code>/calc (3+5)*2</code>.",
        "uk": "🧮 Не зміг порахувати. Перевір запис, наприклад: <code>/calc (3+5)*2</code>.",
        "be": "🧮 Не змог палічыць. Правер запіс, напрыклад: <code>/calc (3+5)*2</code>.",
        "en": "🧮 Could not compute that. Try <code>/calc (3+5)*2</code>.",
    },
    "calc.result": {
        "ru": "🧮 <code>{expr}</code> = <b>{result}</b>",
        "uk": "🧮 <code>{expr}</code> = <b>{result}</b>",
        "be": "🧮 <code>{expr}</code> = <b>{result}</b>",
        "en": "🧮 <code>{expr}</code> = <b>{result}</b>",
    },
    "random.help": {
        "ru": "🎲 Примеры: <code>/random</code>, <code>/random 10</code>, <code>/random 5 20</code>, <code>/random да|нет|может</code>.",
        "uk": "🎲 Приклади: <code>/random</code>, <code>/random 10</code>, <code>/random 5 20</code>, <code>/random так|ні|може</code>.",
        "be": "🎲 Прыклады: <code>/random</code>, <code>/random 10</code>, <code>/random 5 20</code>, <code>/random так|не|можа</code>.",
        "en": "🎲 Examples: <code>/random</code>, <code>/random 10</code>, <code>/random 5 20</code>, <code>/random yes|no|maybe</code>.",
    },
    "random.number": {
        "ru": "🎲 Случайное число от {low} до {high}: <b>{value}</b>",
        "uk": "🎲 Випадкове число від {low} до {high}: <b>{value}</b>",
        "be": "🎲 Выпадковае лік ад {low} да {high}: <b>{value}</b>",
        "en": "🎲 Random number from {low} to {high}: <b>{value}</b>",
    },
    "random.choice": {
        "ru": "🎲 Выпало: <b>{value}</b>",
        "uk": "🎲 Випало: <b>{value}</b>",
        "be": "🎲 Выпала: <b>{value}</b>",
        "en": "🎲 Picked: <b>{value}</b>",
    },
    "coin.result": {
        "ru": "🪙 {value}",
        "uk": "🪙 {value}",
        "be": "🪙 {value}",
        "en": "🪙 {value}",
    },
    "coin.heads": {"ru": "Орёл", "uk": "Орел", "be": "Арол", "en": "Heads"},
    "coin.tails": {"ru": "Решка", "uk": "Решка", "be": "Рэшка", "en": "Tails"},
    "dice.result": {
        "ru": "🎲 Кубик d{sides}: <b>{value}</b>",
        "uk": "🎲 Кубик d{sides}: <b>{value}</b>",
        "be": "🎲 Кубік d{sides}: <b>{value}</b>",
        "en": "🎲 d{sides} roll: <b>{value}</b>",
    },
    "password.result": {
        "ru": "🔐 Пароль на {length} символов:\n<code>{value}</code>\n\n<i>Сохрани его в менеджере паролей.</i>",
        "uk": "🔐 Пароль на {length} символів:\n<code>{value}</code>\n\n<i>Збережи його в менеджері паролів.</i>",
        "be": "🔐 Пароль на {length} сімвалаў:\n<code>{value}</code>\n\n<i>Захавай яго ў мэнэджары пароляў.</i>",
        "en": "🔐 A {length}-character password:\n<code>{value}</code>\n\n<i>Keep it in a password manager.</i>",
    },
    "uuid.result": {
        "ru": "🆔 UUID ({count}):\n<code>{value}</code>",
        "uk": "🆔 UUID ({count}):\n<code>{value}</code>",
        "be": "🆔 UUID ({count}):\n<code>{value}</code>",
        "en": "🆔 UUID ({count}):\n<code>{value}</code>",
    },
    "hash.result": {
        "ru": "🔒 {algo}:\n<code>{value}</code>",
        "uk": "🔒 {algo}:\n<code>{value}</code>",
        "be": "🔒 {algo}:\n<code>{value}</code>",
        "en": "🔒 {algo}:\n<code>{value}</code>",
    },
    "b64.encoded": {
        "ru": "🔁 Base64:\n<code>{value}</code>",
        "uk": "🔁 Base64:\n<code>{value}</code>",
        "be": "🔁 Base64:\n<code>{value}</code>",
        "en": "🔁 Base64:\n<code>{value}</code>",
    },
    "b64.decoded": {
        "ru": "🔁 Раскодировано:\n<code>{value}</code>",
        "uk": "🔁 Розкодовано:\n<code>{value}</code>",
        "be": "🔁 Раскадавана:\n<code>{value}</code>",
        "en": "🔁 Decoded:\n<code>{value}</code>",
    },
    "b64.error": {
        "ru": "🔁 Это не похоже на Base64. Проверь строку.",
        "uk": "🔁 Це не схоже на Base64. Перевір рядок.",
        "be": "🔁 Гэта не падобна на Base64. Правер радок.",
        "en": "🔁 That does not look like Base64. Check the string.",
    },
    "count.result": {
        "ru": "📊 Символов: <b>{chars}</b> · без пробелов: <b>{nospace}</b>\nСлов: <b>{words}</b> · строк: <b>{lines}</b>",
        "uk": "📊 Символів: <b>{chars}</b> · без пробілів: <b>{nospace}</b>\nСлів: <b>{words}</b> · рядків: <b>{lines}</b>",
        "be": "📊 Сімвалаў: <b>{chars}</b> · без прабелаў: <b>{nospace}</b>\nСлоў: <b>{words}</b> · радкоў: <b>{lines}</b>",
        "en": "📊 Characters: <b>{chars}</b> · without spaces: <b>{nospace}</b>\nWords: <b>{words}</b> · lines: <b>{lines}</b>",
    },
    "tool.convert.help": {
        "ru": (
            "🔄 <b>Конвертер единиц</b>\n\n"
            "<code>/convert 10 km mi</code> — длина\n"
            "<code>/convert 1 kg lb</code> — масса\n"
            "<code>/convert 100 F C</code> — температура\n"
            "<code>/convert 1 GB MB</code> — данные\n\n"
            "Поддерживаются мм, см, м, км, дюймы, футы, мили; мг, г, кг, тонны, "
            "унции, фунты; мл, л, галлоны; °C, °F, K; м/с, км/ч, mph, узлы; "
            "байты, KB, MB, GB, KiB, MiB; мс, секунды, минуты, часы, дни, недели; "
            "м², км², гектары, акры."
        ),
        "uk": (
            "🔄 <b>Конвертер одиниць</b>\n\n"
            "<code>/convert 10 km mi</code> — довжина\n"
            "<code>/convert 1 kg lb</code> — маса\n"
            "<code>/convert 100 F C</code> — температура\n"
            "<code>/convert 1 GB MB</code> — дані\n\n"
            "Підтримуються мм, см, м, км, дюйми, фути, милі; мг, г, кг, тонни, "
            "унції, фунти; мл, л, галони; °C, °F, K; м/с, км/год, mph, вузли; "
            "байти, KB, MB, GB, KiB, MiB; мс, секунди, хвилини, години, дні, тижні; "
            "м², км², гектари, акри."
        ),
        "be": (
            "🔄 <b>Канвертар адзінак</b>\n\n"
            "<code>/convert 10 km mi</code> — даўжыня\n"
            "<code>/convert 1 kg lb</code> — маса\n"
            "<code>/convert 100 F C</code> — тэмпература\n"
            "<code>/convert 1 GB MB</code> — даныя\n\n"
            "Падтрымліваюцца мм, см, м, км, цалі, футы, мілі; мг, г, кг, тоны, "
            "унцыі, фунты; мл, л, галоны; °C, °F, K; м/с, км/г, mph, вузлы; "
            "байты, KB, MB, GB, KiB, MiB; мс, секунды, хвіліны, гадзіны, дні, тыдні; "
            "м², км², гектары, акры."
        ),
        "en": (
            "🔄 <b>Unit converter</b>\n\n"
            "<code>/convert 10 km mi</code> — length\n"
            "<code>/convert 1 kg lb</code> — mass\n"
            "<code>/convert 100 F C</code> — temperature\n"
            "<code>/convert 1 GB MB</code> — data\n\n"
            "Supports mm, cm, m, km, inches, feet, miles; mg, g, kg, tonnes, "
            "ounces, pounds; ml, l, gallons; °C, °F, K; m/s, km/h, mph, knots; "
            "bytes, KB, MB, GB, KiB, MiB; ms, seconds, minutes, hours, days, weeks; "
            "m², km², hectares, acres."
        ),
    },
    "tool.convert.result": {
        "ru": "🔄 <b>{value} {source}</b> = <b>{result} {target}</b>",
        "uk": "🔄 <b>{value} {source}</b> = <b>{result} {target}</b>",
        "be": "🔄 <b>{value} {source}</b> = <b>{result} {target}</b>",
        "en": "🔄 <b>{value} {source}</b> = <b>{result} {target}</b>",
    },
    "tool.convert.bad": {
        "ru": "🔄 Не понял единицы. Обе должны быть из одной категории, например <code>/convert 10 km mi</code>.",
        "uk": "🔄 Не зрозумів одиниці. Обидві мають бути з однієї категорії, наприклад <code>/convert 10 km mi</code>.",
        "be": "🔄 Не зразумеў адзінкі. Абедзве павінны быць з адной катэгорыі, напрыклад <code>/convert 10 km mi</code>.",
        "en": "🔄 I couldn't read those units. Both must be from the same category, e.g. <code>/convert 10 km mi</code>.",
    },
    "tool.date.help": {
        "ru": "📅 <code>/date</code> — сейчас\n<code>/date 1700000000</code> — из Unix-времени\n<code>/date 2026-11-29 15:30</code> — в Unix-время\n<code>/date 29.11.2026</code> — тоже можно.",
        "uk": "📅 <code>/date</code> — зараз\n<code>/date 1700000000</code> — з Unix-часу\n<code>/date 2026-11-29 15:30</code> — в Unix-час\n<code>/date 29.11.2026</code> — теж можна.",
        "be": "📅 <code>/date</code> — зараз\n<code>/date 1700000000</code> — з Unix-часу\n<code>/date 2026-11-29 15:30</code> — у Unix-час\n<code>/date 29.11.2026</code> — таксама можна.",
        "en": "📅 <code>/date</code> — now\n<code>/date 1700000000</code> — from Unix time\n<code>/date 2026-11-29 15:30</code> — to Unix time\n<code>/date 29.11.2026</code> — also accepted.",
    },
    "tool.date.result": {
        "ru": "📅 <b>{utc}</b> UTC · <b>{local}</b> {zone}\n🕒 Unix: <code>{timestamp}</code>\n📆 ISO: <code>{iso}</code>",
        "uk": "📅 <b>{utc}</b> UTC · <b>{local}</b> {zone}\n🕒 Unix: <code>{timestamp}</code>\n📆 ISO: <code>{iso}</code>",
        "be": "📅 <b>{utc}</b> UTC · <b>{local}</b> {zone}\n🕒 Unix: <code>{timestamp}</code>\n📆 ISO: <code>{iso}</code>",
        "en": "📅 <b>{utc}</b> UTC · <b>{local}</b> {zone}\n🕒 Unix: <code>{timestamp}</code>\n📆 ISO: <code>{iso}</code>",
    },
    "tool.date.bad": {
        "ru": "📅 Не понял дату. Примеры: <code>/date 1700000000</code>, <code>/date 2026-11-29 15:30</code> или <code>/date 29.11.2026</code>.",
        "uk": "📅 Не зрозумів дату. Приклади: <code>/date 1700000000</code>, <code>/date 2026-11-29 15:30</code> або <code>/date 29.11.2026</code>.",
        "be": "📅 Не зразумеў дату. Прыклады: <code>/date 1700000000</code>, <code>/date 2026-11-29 15:30</code> або <code>/date 29.11.2026</code>.",
        "en": "📅 I couldn't parse that date. Try <code>/date 1700000000</code>, <code>/date 2026-11-29 15:30</code> or <code>/date 29.11.2026</code>.",
    },
    "date.zone": {"ru": "Москва", "uk": "Київ", "be": "Мінск", "en": "Moscow"},
    "tool.color.help": {
        "ru": "🎨 Пришли цвет: <code>/color #FF8800</code>, <code>/color 255 136 0</code> или <code>/color rgb(255, 136, 0)</code>.",
        "uk": "🎨 Надішли колір: <code>/color #FF8800</code>, <code>/color 255 136 0</code> або <code>/color rgb(255, 136, 0)</code>.",
        "be": "🎨 Дай колер: <code>/color #FF8800</code>, <code>/color 255 136 0</code> або <code>/color rgb(255, 136, 0)</code>.",
        "en": "🎨 Send a color: <code>/color #FF8800</code>, <code>/color 255 136 0</code> or <code>/color rgb(255, 136, 0)</code>.",
    },
    "tool.color.result": {
        "ru": "🎨 <b>{hex}</b>\nRGB: <code>{red}, {green}, {blue}</code>\nHSL: <code>{hue}°, {saturation}%, {lightness}%</code>",
        "uk": "🎨 <b>{hex}</b>\nRGB: <code>{red}, {green}, {blue}</code>\nHSL: <code>{hue}°, {saturation}%, {lightness}%</code>",
        "be": "🎨 <b>{hex}</b>\nRGB: <code>{red}, {green}, {blue}</code>\nHSL: <code>{hue}°, {saturation}%, {lightness}%</code>",
        "en": "🎨 <b>{hex}</b>\nRGB: <code>{red}, {green}, {blue}</code>\nHSL: <code>{hue}°, {saturation}%, {lightness}%</code>",
    },
    "tool.qr.help": {
        "ru": "🧾 Пришли текст или ссылку: <code>/qr https://example.com</code>.",
        "uk": "🧾 Надішли текст або посилання: <code>/qr https://example.com</code>.",
        "be": "🧾 Дай тэкст або спасылку: <code>/qr https://example.com</code>.",
        "en": "🧾 Send text or a link: <code>/qr https://example.com</code>.",
    },
    "tool.qr.caption": {
        "ru": "🧾 <b>QR-код готов</b>\n<code>{text}</code>",
        "uk": "🧾 <b>QR-код готовий</b>\n<code>{text}</code>",
        "be": "🧾 <b>QR-код гатовы</b>\n<code>{text}</code>",
        "en": "🧾 <b>QR code ready</b>\n<code>{text}</code>",
    },
    "tool.qr.long": {
        "ru": "🧾 Слишком длинный текст для QR: максимум {limit} символов.",
        "uk": "🧾 Занадто довгий текст для QR: максимум {limit} символів.",
        "be": "🧾 Занадта доўгі тэкст для QR: максімум {limit} сімвалаў.",
        "en": "🧾 Text is too long for a QR code: {limit} characters max.",
    },
    "tool.qr.bad": {
        "ru": "🧾 Не получилось собрать QR-код. Попробуй текст покороче.",
        "uk": "🧾 Не вдалося зібрати QR-код. Спробуй коротший текст.",
        "be": "🧾 Не атрымалася сабраць QR-код. Паспрабуй карацейшы тэкст.",
        "en": "🧾 Couldn't generate the QR code. Try shorter text.",
    },
    "tool.base.help": {
        "ru": "🔢 <code>/base 255</code> — показать 2/8/10/16\n<code>/base ff hex</code> — разобрать hex\n<code>/base ff hex dec</code> — hex → dec\nОснования: 2–36, bin/oct/dec/hex.",
        "uk": "🔢 <code>/base 255</code> — показати 2/8/10/16\n<code>/base ff hex</code> — розібрати hex\n<code>/base ff hex dec</code> — hex → dec\nОснови: 2–36, bin/oct/dec/hex.",
        "be": "🔢 <code>/base 255</code> — паказаць 2/8/10/16\n<code>/base ff hex</code> — разабраць hex\n<code>/base ff hex dec</code> — hex → dec\nАсновы: 2–36, bin/oct/dec/hex.",
        "en": "🔢 <code>/base 255</code> — show 2/8/10/16\n<code>/base ff hex</code> — parse hex\n<code>/base ff hex dec</code> — hex → dec\nBases: 2–36, bin/oct/dec/hex.",
    },
    "tool.base.result": {
        "ru": "🔢 <b>DEC</b>\n<code>{dec}</code>\n\nHEX: <code>{hex}</code>\nBIN: <code>{binary}</code>\nOCT: <code>{octal}</code>",
        "uk": "🔢 <b>DEC</b>\n<code>{dec}</code>\n\nHEX: <code>{hex}</code>\nBIN: <code>{binary}</code>\nOCT: <code>{octal}</code>",
        "be": "🔢 <b>DEC</b>\n<code>{dec}</code>\n\nHEX: <code>{hex}</code>\nBIN: <code>{binary}</code>\nOCT: <code>{octal}</code>",
        "en": "🔢 <b>DEC</b>\n<code>{dec}</code>\n\nHEX: <code>{hex}</code>\nBIN: <code>{binary}</code>\nOCT: <code>{octal}</code>",
    },
    "tool.base.converted": {
        "ru": "↳ Основание {base}: <code>{value}</code>",
        "uk": "↳ Основа {base}: <code>{value}</code>",
        "be": "↳ Аснова {base}: <code>{value}</code>",
        "en": "↳ Base {base}: <code>{value}</code>",
    },
    "tool.base.bad": {
        "ru": "🔢 Не понял число или основание. Пример: <code>/base ff hex dec</code>.",
        "uk": "🔢 Не зрозумів число або основу. Приклад: <code>/base ff hex dec</code>.",
        "be": "🔢 Не зразумеў лік або аснову. Прыклад: <code>/base ff hex dec</code>.",
        "en": "🔢 I couldn't parse the number or base. Example: <code>/base ff hex dec</code>.",
    },
    "tool.url.help": {
        "ru": "🔗 <b>URL-кодирование</b>\n<code>/url encode привет мир</code>\n<code>/url decode %D0%BF%D1%80%D0%B8%D0%B2%D0%B5%D1%82</code>",
        "uk": "🔗 <b>URL-кодування</b>\n<code>/url encode привіт світ</code>\n<code>/url decode %D0%BF%D1%80%D0%B8%D0%B2%D1%96%D1%82</code>",
        "be": "🔗 <b>URL-кадаванне</b>\n<code>/url encode прывітанне свет</code>\n<code>/url decode %D0%BF%D1%80%D1%8B%D0%B2%D1%96%D1%82%D0%B0%D0%BD%D0%BD%D0%B5</code>",
        "en": "🔗 <b>URL encoding</b>\n<code>/url encode hello world</code>\n<code>/url decode hello%20world</code>",
    },
    "tool.url.encoded": {
        "ru": "🔗 URL-код:\n<code>{value}</code>",
        "uk": "🔗 URL-код:\n<code>{value}</code>",
        "be": "🔗 URL-код:\n<code>{value}</code>",
        "en": "🔗 URL-encoded:\n<code>{value}</code>",
    },
    "tool.url.decoded": {
        "ru": "🔗 Раскодировано:\n<code>{value}</code>",
        "uk": "🔗 Розкодовано:\n<code>{value}</code>",
        "be": "🔗 Раскадавана:\n<code>{value}</code>",
        "en": "🔗 Decoded:\n<code>{value}</code>",
    },
    "tool.url.bad": {
        "ru": "🔗 Некорректная URL-строка. Проверь %-последовательности.",
        "uk": "🔗 Некоректний URL-рядок. Перевір %-послідовності.",
        "be": "🔗 Некарэктны URL-радок. Правер %-паслядоўнасці.",
        "en": "🔗 Invalid URL string. Check the %-escapes.",
    },
    "id.result": {
        "ru": "🪪 Твой ID: <code>{user_id}</code>\n💬 ID чата: <code>{chat_id}</code>{reply}",
        "uk": "🪪 Твій ID: <code>{user_id}</code>\n💬 ID чату: <code>{chat_id}</code>{reply}",
        "be": "🪪 Твой ID: <code>{user_id}</code>\n💬 ID чата: <code>{chat_id}</code>{reply}",
        "en": "🪪 Your ID: <code>{user_id}</code>\n💬 Chat ID: <code>{chat_id}</code>{reply}",
    },
    "id.reply": {
        "ru": "\n↩️ Автор сообщения: <b>{name}</b>, ID <code>{user_id}</code>",
        "uk": "\n↩️ Автор повідомлення: <b>{name}</b>, ID <code>{user_id}</code>",
        "be": "\n↩️ Аўтар паведамлення: <b>{name}</b>, ID <code>{user_id}</code>",
        "en": "\n↩️ Message author: <b>{name}</b>, ID <code>{user_id}</code>",
    },
    "ping.checking": {
        "ru": "🏓 Пингую…",
        "uk": "🏓 Пінгую…",
        "be": "🏓 Пінгую…",
        "en": "🏓 Pinging…",
    },
    "ping.result": {
        "ru": "🏓 Понг!\nЗадержка: <b>{ms} мс</b>\n🕒 {time}",
        "uk": "🏓 Понг!\nЗатримка: <b>{ms} мс</b>\n🕒 {time}",
        "be": "🏓 Понг!\nЗатрымка: <b>{ms} мс</b>\n🕒 {time}",
        "en": "🏓 Pong!\nLatency: <b>{ms} ms</b>\n🕒 {time}",
    },
    "time.result": {
        "ru": "🕒 UTC: <b>{utc}</b> · 🇷🇺 Москва: <b>{msk}</b>\n📅 {date}",
        "uk": "🕒 UTC: <b>{utc}</b> · 🇺🇦 Київ: <b>{msk}</b>\n📅 {date}",
        "be": "🕒 UTC: <b>{utc}</b> · 🇧🇾 Мінск: <b>{msk}</b>\n📅 {date}",
        "en": "🕒 UTC: <b>{utc}</b> · 🇷🇺 Moscow: <b>{msk}</b>\n📅 {date}",
    },
    "todo.help": {
        "ru": "📝 <code>/todo add купить хлеб</code> · <code>/todo</code> — список · <code>/todo done 1</code> · <code>/todo clear</code>",
        "uk": "📝 <code>/todo add купити хліб</code> · <code>/todo</code> — список · <code>/todo done 1</code> · <code>/todo clear</code>",
        "be": "📝 <code>/todo add купіць хлеб</code> · <code>/todo</code> — спіс · <code>/todo done 1</code> · <code>/todo clear</code>",
        "en": "📝 <code>/todo add buy bread</code> · <code>/todo</code> — list · <code>/todo done 1</code> · <code>/todo clear</code>",
    },
    "todo.empty": {
        "ru": "📝 Список дел пуст. Добавь: <code>/todo add купить хлеб</code>",
        "uk": "📝 Список справ порожній. Додай: <code>/todo add купити хліб</code>",
        "be": "📝 Спіс спраў пусты. Дадай: <code>/todo add купіць хлеб</code>",
        "en": "📝 Your to-do list is empty. Add one: <code>/todo add buy bread</code>",
    },
    "todo.list": {
        "ru": "📝 <b>Дела ({count})</b>\n{items}",
        "uk": "📝 <b>Справи ({count})</b>\n{items}",
        "be": "📝 <b>Справы ({count})</b>\n{items}",
        "en": "📝 <b>To-do ({count})</b>\n{items}",
    },
    "todo.added": {
        "ru": "📝 Добавлено: <b>{item}</b>",
        "uk": "📝 Додано: <b>{item}</b>",
        "be": "📝 Дададзена: <b>{item}</b>",
        "en": "📝 Added: <b>{item}</b>",
    },
    "todo.done": {
        "ru": "✅ Готово: <s>{item}</s>",
        "uk": "✅ Готово: <s>{item}</s>",
        "be": "✅ Гатово: <s>{item}</s>",
        "en": "✅ Done: <s>{item}</s>",
    },
    "todo.cleared": {
        "ru": "🧹 Список дел очищен.",
        "uk": "🧹 Список справ очищено.",
        "be": "🧹 Спіс спраў ачышчаны.",
        "en": "🧹 To-do list cleared.",
    },
    "todo.bad_index": {
        "ru": "📝 Такого номера нет. Открой список: <code>/todo</code>",
        "uk": "📝 Такого номера немає. Відкрий список: <code>/todo</code>",
        "be": "📝 Такога нумара няма. Адкрый спіс: <code>/todo</code>",
        "en": "📝 No such number. Open the list: <code>/todo</code>",
    },
    "todo.full": {
        "ru": "📝 В списке уже {limit} дел. Удали что-нибудь: <code>/todo done 1</code>",
        "uk": "📝 У списку вже {limit} справ. Видали щось: <code>/todo done 1</code>",
        "be": "📝 У спісе ўжо {limit} спраў. Выдалі нешта: <code>/todo done 1</code>",
        "en": "📝 The list already has {limit} items. Remove one: <code>/todo done 1</code>",
    },
    "stats.body": {
        "ru": "📈 <b>Моя статистика</b>\n\n💵 Баланс: <b>{balance}</b>\nРасход: {spent_today} сегодня · {spent} всего\nОтвет ИИ: {text_cost} · картинка: {image_cost}\n💬 Запросов: {used} сегодня · {total} всего\n🔥 Серия бонусов: {streak} дн.\n👥 Приглашено: {invites}",
        "uk": "📈 <b>Моя статистика</b>\n\n💵 Баланс: <b>{balance}</b>\nВитрати: {spent_today} сьогодні · {spent} усього\nВідповідь ШІ: {text_cost} · картинка: {image_cost}\n💬 Запитів: {used} сьогодні · {total} усього\n🔥 Серія бонусів: {streak} дн.\n👥 Запрошено: {invites}",
        "be": "📈 <b>Мая статыстыка</b>\n\n💵 Баланс: <b>{balance}</b>\nВыдаткі: {spent_today} сёння · {spent} усяго\nАдказ ШІ: {text_cost} · малюнак: {image_cost}\n💬 Запытаў: {used} сёння · {total} усяго\n🔥 Серыя бонусаў: {streak} дз.\n👥 Запрошана: {invites}",
        "en": "📈 <b>My stats</b>\n\n💵 Balance: <b>{balance}</b>\nSpent: {spent_today} today · {spent} total\nAI answer: {text_cost} · image: {image_cost}\n💬 Requests: {used} today · {total} total\n🔥 Bonus streak: {streak} day(s)\n👥 Invited: {invites}",
    },
    "tool.private": {
        "ru": "🔒 Эта команда работает в личке. Напиши мне: @{username}",
        "uk": "🔒 Ця команда працює в особистих. Напиши мені: @{username}",
        "be": "🔒 Гэтая каманда працуе ў асабістых. Напішы мне: @{username}",
        "en": "🔒 This command works in private. Message me: @{username}",
    },
    "tool.need_text": {
        "ru": "✍️ Напиши текст после команды или ответь на сообщение.",
        "uk": "✍️ Напиши текст після команди або відповідай на повідомлення.",
        "be": "✍️ Напішы тэкст пасля каманды або адкажы на паведамленне.",
        "en": "✍️ Send the text after the command or reply to a message.",
    },
    "quiz.help": {
        "ru": "❓ Напиши тему: <code>/quiz дроби</code> или ответь на текст — составлю тест из 5 вопросов.",
        "uk": "❓ Напиши тему: <code>/quiz дроби</code> або відповідай на текст — складу тест із 5 питань.",
        "be": "❓ Напішы тэму: <code>/quiz дробі</code> або адкажы на тэкст — складу тэст з 5 пытанняў.",
        "en": "❓ Send a topic: <code>/quiz fractions</code> or reply to a text — I'll make a 5-question quiz.",
    },
    "tool.rewrite.help": {
        "ru": "✍️ Пришли текст после команды или ответь на сообщение: <code>/rewrite текст</code>.",
        "uk": "✍️ Надішли текст після команди або відповідай на повідомлення: <code>/rewrite текст</code>.",
        "be": "✍️ Дай тэкст пасля каманды або адкажы на паведамленне: <code>/rewrite тэкст</code>.",
        "en": "✍️ Send the text after the command or reply to a message: <code>/rewrite text</code>.",
    },
    "tool.proofread.help": {
        "ru": "🔎 Пришли текст после команды или ответь на сообщение: <code>/proofread текст</code>.",
        "uk": "🔎 Надішли текст після команди або відповідай на повідомлення: <code>/proofread текст</code>.",
        "be": "🔎 Дай тэкст пасля каманды або адкажы на паведамленне: <code>/proofread тэкст</code>.",
        "en": "🔎 Send the text after the command or reply to a message: <code>/proofread text</code>.",
    },
    "tool.email.help": {
        "ru": "📧 Опиши письмо: <code>/email написать клиенту про перенос встречи на пятницу</code>.",
        "uk": "📧 Опиши лист: <code>/email написати клієнту про перенесення зустрічі на п'ятницю</code>.",
        "be": "📧 Апішы ліст: <code>/email напісаць кліенту пра перанос сустрэчы на пятніцу</code>.",
        "en": "📧 Describe the email: <code>/email write to a client about moving the meeting to Friday</code>.",
    },
    "tool.plan.help": {
        "ru": "🗓 Напиши цель: <code>/plan выучить Python за 3 месяца</code>.",
        "uk": "🗓 Напиши мету: <code>/plan вивчити Python за 3 місяці</code>.",
        "be": "🗓 Напішы мэту: <code>/plan вывучыць Python за 3 месяцы</code>.",
        "en": "🗓 Send a goal: <code>/plan learn Python in 3 months</code>.",
    },
    "tool.ideas.help": {
        "ru": "💡 Напиши тему: <code>/ideas подарок другу до 2000 рублей</code>.",
        "uk": "💡 Напиши тему: <code>/ideas подарунок другу до 2000 гривень</code>.",
        "be": "💡 Напішы тэму: <code>/ideas падарунак сябру да 2000 рублёў</code>.",
        "en": "💡 Send a topic: <code>/ideas a gift for a friend under $50</code>.",
    },
    "tool.outline.help": {
        "ru": "🧭 Напиши тему: <code>/outline доклад про искусственный интеллект</code>.",
        "uk": "🧭 Напиши тему: <code>/outline доповідь про штучний інтелект</code>.",
        "be": "🧭 Напішы тэму: <code>/outline даклад пра штучны інтэлект</code>.",
        "en": "🧭 Send a topic: <code>/outline a report on artificial intelligence</code>.",
    },
    "help.tools": {
        "ru": "\n<b>Инструменты и учёба</b>\n<code>/tools</code> — все быстрые команды: калькулятор, генераторы, перевод, тест.\nЕщё: <code>/remind 10м текст</code> — напоминание, <code>/timer 10м</code> — таймер, <code>/poll Вопрос | A | B</code> — опрос, <code>/card add Вопрос | Ответ</code> — карточки.\nВ группах тоже работают: <code>/calc</code>, <code>/random</code>, <code>/coin</code>, <code>/dice</code>, <code>/count</code>, <code>/id</code>, <code>/ping</code>, <code>/time</code>, <code>/translate</code>.\n",
        "uk": "\n<b>Інструменти й навчання</b>\n<code>/tools</code> — усі швидкі команди: калькулятор, генератори, переклад, тест.\nЩе: <code>/remind 10х текст</code> — нагадування, <code>/timer 10х</code> — таймер, <code>/poll Питання | A | B</code> — опитування, <code>/card add Питання | Відповідь</code> — картки.\nУ групах теж працюють: <code>/calc</code>, <code>/random</code>, <code>/coin</code>, <code>/dice</code>, <code>/count</code>, <code>/id</code>, <code>/ping</code>, <code>/time</code>, <code>/translate</code>.\n",
        "be": "\n<b>Інструменты і вучоба</b>\n<code>/tools</code> — усе хуткія каманды: калькулятар, генератары, пераклад, тэст.\nЯшчэ: <code>/remind 10х тэкст</code> — напамін, <code>/timer 10х</code> — таймер, <code>/poll Пытанне | A | B</code> — апытанне, <code>/card add Пытанне | Адказ</code> — карткі.\nУ групах таксама працуюць: <code>/calc</code>, <code>/random</code>, <code>/coin</code>, <code>/dice</code>, <code>/count</code>, <code>/id</code>, <code>/ping</code>, <code>/time</code>, <code>/translate</code>.\n",
        "en": "\n<b>Tools and study</b>\n<code>/tools</code> — all quick commands: calculator, generators, translation, quiz.\nAlso: <code>/remind 10m text</code> — reminder, <code>/timer 10m</code> — timer, <code>/poll Question | A | B</code> — poll, <code>/card add Question | Answer</code> — flashcards.\nThey also work in groups: <code>/calc</code>, <code>/random</code>, <code>/coin</code>, <code>/dice</code>, <code>/count</code>, <code>/id</code>, <code>/ping</code>, <code>/time</code>, <code>/translate</code>.\n",
    },
    # ------------------------------------------------------------------ напоминания
    "rem.help": {
        "ru": (
            "⏰ <b>Напоминания</b>\n\n"
            "<code>/remind 10м выпить воды</code>\n"
            "Форматы: <code>30с</code>, <code>15м</code>, <code>2ч</code>, <code>1д</code>, "
            "<code>1ч30м</code>. Без единицы число — это минуты.\n\n"
            "📋 <code>/reminders</code> — мои напоминания\n"
            "❌ <code>/unremind 1</code> — отменить по номеру"
        ),
        "uk": (
            "⏰ <b>Нагадування</b>\n\n"
            "<code>/remind 10х випити води</code>\n"
            "Формати: <code>30с</code>, <code>15х</code>, <code>2г</code>, <code>1д</code>, "
            "<code>1г30х</code>. Без одиниці число — це хвилини.\n\n"
            "📋 <code>/reminders</code> — мої нагадування\n"
            "❌ <code>/unremind 1</code> — скасувати за номером"
        ),
        "be": (
            "⏰ <b>Напаміны</b>\n\n"
            "<code>/remind 10х выпіць вады</code>\n"
            "Фарматы: <code>30с</code>, <code>15х</code>, <code>2г</code>, <code>1д</code>, "
            "<code>1г30х</code>. Без адзінкі лік — гэта хвіліны.\n\n"
            "📋 <code>/reminders</code> — мае напаміны\n"
            "❌ <code>/unremind 1</code> — адмяніць па нумары"
        ),
        "en": (
            "⏰ <b>Reminders</b>\n\n"
            "<code>/remind 10m drink water</code>\n"
            "Formats: <code>30s</code>, <code>15m</code>, <code>2h</code>, <code>1d</code>, "
            "<code>1h30m</code>. A bare number means minutes.\n\n"
            "📋 <code>/reminders</code> — my reminders\n"
            "❌ <code>/unremind 1</code> — cancel by number"
        ),
    },
    "rem.default_text": {
        "ru": "не забудь про важное дело",
        "uk": "не забудь про важливу справу",
        "be": "не забудзь пра важную справу",
        "en": "don't forget your important task",
    },
    "rem.set": {
        "ru": "✅ Напомню через <b>{when}</b>:\n{text}\n\n<i>Номер {id}. Отменить: /unremind {id}</i>",
        "uk": "✅ Нагадаю через <b>{when}</b>:\n{text}\n\n<i>Номер {id}. Скасувати: /unremind {id}</i>",
        "be": "✅ Нагадаю праз <b>{when}</b>:\n{text}\n\n<i>Нумар {id}. Адмяніць: /unremind {id}</i>",
        "en": "✅ I'll remind you in <b>{when}</b>:\n{text}\n\n<i>Number {id}. Cancel: /unremind {id}</i>",
    },
    "rem.fired": {
        "ru": "🔔 <b>Напоминание!</b>\n{text}",
        "uk": "🔔 <b>Нагадування!</b>\n{text}",
        "be": "🔔 <b>Напамін!</b>\n{text}",
        "en": "🔔 <b>Reminder!</b>\n{text}",
    },
    "rem.empty": {
        "ru": "📋 Активных напоминаний нет. Создать: <code>/remind 10м выпить воды</code>",
        "uk": "📋 Активних нагадувань немає. Створити: <code>/remind 10х випити води</code>",
        "be": "📋 Актыўных напамінаў няма. Стварыць: <code>/remind 10х выпіць вады</code>",
        "en": "📋 No active reminders. Create one: <code>/remind 10m drink water</code>",
    },
    "rem.list": {
        "ru": "📋 <b>Напоминания ({count})</b>\n{items}\n\n<i>Отменить: /unremind номер</i>",
        "uk": "📋 <b>Нагадування ({count})</b>\n{items}\n\n<i>Скасувати: /unremind номер</i>",
        "be": "📋 <b>Напаміны ({count})</b>\n{items}\n\n<i>Адмяніць: /unremind нумар</i>",
        "en": "📋 <b>Reminders ({count})</b>\n{items}\n\n<i>Cancel: /unremind number</i>",
    },
    "rem.in_time": {
        "ru": "через {when}",
        "uk": "через {when}",
        "be": "праз {when}",
        "en": "in {when}",
    },
    "rem.full": {
        "ru": "⏰ Уже {limit} напоминаний — это максимум. Убери лишнее: /unremind 1",
        "uk": "⏰ Уже {limit} нагадувань — це максимум. Прибери зайве: /unremind 1",
        "be": "⏰ Ужо {limit} напамінаў — гэта максімум. Прыбяры лішняе: /unremind 1",
        "en": "⏰ You already have {limit} reminders, the maximum. Remove one: /unremind 1",
    },
    "rem.unremind_help": {
        "ru": "❌ Напиши номер: <code>/unremind 1</code>. Номера видно в /reminders.",
        "uk": "❌ Напиши номер: <code>/unremind 1</code>. Номери видно в /reminders.",
        "be": "❌ Напішы нумар: <code>/unremind 1</code>. Нумары відаць у /reminders.",
        "en": "❌ Send a number: <code>/unremind 1</code>. Numbers are shown in /reminders.",
    },
    "rem.not_found": {
        "ru": "❌ Напоминания №{id} нет. Посмотри список: /reminders",
        "uk": "❌ Нагадування №{id} немає. Подивись список: /reminders",
        "be": "❌ Напаміну №{id} няма. Паглядзі спіс: /reminders",
        "en": "❌ No reminder #{id}. Check the list: /reminders",
    },
    "rem.removed": {
        "ru": "✅ Напоминание №{id} отменено.",
        "uk": "✅ Нагадування №{id} скасовано.",
        "be": "✅ Напамін №{id} адменены.",
        "en": "✅ Reminder #{id} cancelled.",
    },
    # ------------------------------------------------------------------ таймер
    "timer.help": {
        "ru": (
            "⏳ <b>Таймер</b>\n\n"
            "<code>/timer 10м</code> — через 10 минут\n"
            "<code>/timer 1ч30м перерыв</code> — со своим текстом\n"
            "Без аргумента — таймер Помодоро на 25 минут.\n"
            "Остановить: <code>/timer стоп</code>"
        ),
        "uk": (
            "⏳ <b>Таймер</b>\n\n"
            "<code>/timer 10х</code> — через 10 хвилин\n"
            "<code>/timer 1г30х перерва</code> — зі своїм текстом\n"
            "Без аргументу — таймер Помодоро на 25 хвилин.\n"
            "Зупинити: <code>/timer стоп</code>"
        ),
        "be": (
            "⏳ <b>Таймер</b>\n\n"
            "<code>/timer 10х</code> — праз 10 хвілін\n"
            "<code>/timer 1г30х перапынак</code> — са сваім тэкстам\n"
            "Без аргументу — таймер Памадора на 25 хвілін.\n"
            "Спыніць: <code>/timer стоп</code>"
        ),
        "en": (
            "⏳ <b>Timer</b>\n\n"
            "<code>/timer 10m</code> — in 10 minutes\n"
            "<code>/timer 1h30m break</code> — with your own text\n"
            "With no argument — a 25-minute Pomodoro timer.\n"
            "Stop: <code>/timer stop</code>"
        ),
    },
    "rem.timer_default": {
        "ru": "время вышло",
        "uk": "час вийшов",
        "be": "час выйшаў",
        "en": "time is up",
    },
    "rem.timer_set": {
        "ru": "⏳ Таймер на <b>{when}</b> запущен.\n{text}\n\n<i>Остановить: /timer стоп</i>",
        "uk": "⏳ Таймер на <b>{when}</b> запущено.\n{text}\n\n<i>Зупинити: /timer стоп</i>",
        "be": "⏳ Таймер на <b>{when}</b> запушчаны.\n{text}\n\n<i>Спыніць: /timer стоп</i>",
        "en": "⏳ Timer set for <b>{when}</b>.\n{text}\n\n<i>Stop: /timer stop</i>",
    },
    "rem.timer_fired": {
        "ru": "⏳ <b>Таймер сработал!</b>\n{text}",
        "uk": "⏳ <b>Таймер спрацював!</b>\n{text}",
        "be": "⏳ <b>Таймер спрацаваў!</b>\n{text}",
        "en": "⏳ <b>Timer finished!</b>\n{text}",
    },
    "rem.timer_stopped": {
        "ru": "⏹ Остановлено таймеров: <b>{count}</b>.",
        "uk": "⏹ Зупинено таймерів: <b>{count}</b>.",
        "be": "⏹ Спынена таймераў: <b>{count}</b>.",
        "en": "⏹ Timers stopped: <b>{count}</b>.",
    },
    # ------------------------------------------------------------------ опросы
    "poll.help": {
        "ru": (
            "📊 <b>Опрос</b>\n\n"
            "<code>/poll Обед? | Пицца | Суши</code>\n"
            "Вопрос и варианты — через <code>|</code>, от 2 до 10 вариантов.\n"
            "Несколько ответов: <code>/poll -m Вопрос | A | B</code>"
        ),
        "uk": (
            "📊 <b>Опитування</b>\n\n"
            "<code>/poll Обід? | Піца | Суші</code>\n"
            "Питання й варіанти — через <code>|</code>, від 2 до 10 варіантів.\n"
            "Кілька відповідей: <code>/poll -m Питання | A | B</code>"
        ),
        "be": (
            "📊 <b>Апытанне</b>\n\n"
            "<code>/poll Абед? | Піца | Сушы</code>\n"
            "Пытанне і варыянты — праз <code>|</code>, ад 2 да 10 варыянтаў.\n"
            "Некалькі адказаў: <code>/poll -m Пытанне | A | B</code>"
        ),
        "en": (
            "📊 <b>Poll</b>\n\n"
            "<code>/poll Lunch? | Pizza | Sushi</code>\n"
            "Question and options separated by <code>|</code>, 2 to 10 options.\n"
            "Multiple answers: <code>/poll -m Question | A | B</code>"
        ),
    },
    "poll.error": {
        "ru": "📊 Нужно 2–10 вариантов: <code>/poll Вопрос | вариант 1 | вариант 2</code>",
        "uk": "📊 Потрібно 2–10 варіантів: <code>/poll Питання | варіант 1 | варіант 2</code>",
        "be": "📊 Патрэбна 2–10 варыянтаў: <code>/poll Пытанне | варыянт 1 | варыянт 2</code>",
        "en": "📊 Need 2–10 options: <code>/poll Question | option 1 | option 2</code>",
    },
    "poll.sent": {
        "ru": "📊 Опрос создан.",
        "uk": "📊 Опитування створено.",
        "be": "📊 Апытанне створана.",
        "en": "📊 Poll created.",
    },
    # ------------------------------------------------------------------ карточки
    "card.help": {
        "ru": (
            "🃏 <b>Карточки для запоминания</b>\n\n"
            "<code>/card add Вопрос | Ответ</code> — добавить\n"
            "<code>/card</code> — случайная карточка с кнопкой «Показать ответ»\n"
            "<code>/cards</code> — все карточки\n"
            "<code>/card del 1</code> · <code>/card clear</code>\n\n"
            "<i>До 100 карточек. Удобно для формул, слов и дат.</i>"
        ),
        "uk": (
            "🃏 <b>Картки для запам'ятовування</b>\n\n"
            "<code>/card add Питання | Відповідь</code> — додати\n"
            "<code>/card</code> — випадкова картка з кнопкою «Показати відповідь»\n"
            "<code>/cards</code> — усі картки\n"
            "<code>/card del 1</code> · <code>/card clear</code>\n\n"
            "<i>До 100 карток. Зручно для формул, слів і дат.</i>"
        ),
        "be": (
            "🃏 <b>Карткі для запамінання</b>\n\n"
            "<code>/card add Пытанне | Адказ</code> — дадаць\n"
            "<code>/card</code> — выпадковая картка з кнопкай «Паказаць адказ»\n"
            "<code>/cards</code> — усе карткі\n"
            "<code>/card del 1</code> · <code>/card clear</code>\n\n"
            "<i>Да 100 картак. Зручна для формул, слоў і дат.</i>"
        ),
        "en": (
            "🃏 <b>Flashcards</b>\n\n"
            "<code>/card add Question | Answer</code> — add one\n"
            "<code>/card</code> — a random card with a “Show answer” button\n"
            "<code>/cards</code> — all cards\n"
            "<code>/card del 1</code> · <code>/card clear</code>\n\n"
            "<i>Up to 100 cards. Handy for formulas, words and dates.</i>"
        ),
    },
    "card.empty": {
        "ru": "🃏 Карточек нет. Добавь первую: <code>/card add Вопрос | Ответ</code>",
        "uk": "🃏 Карток немає. Додай першу: <code>/card add Питання | Відповідь</code>",
        "be": "🃏 Картак няма. Дадай першую: <code>/card add Пытанне | Адказ</code>",
        "en": "🃏 No cards yet. Add the first: <code>/card add Question | Answer</code>",
    },
    "card.added": {
        "ru": "🃏 Карточка №{id} добавлена.\n<b>{question}</b>",
        "uk": "🃏 Картка №{id} додана.\n<b>{question}</b>",
        "be": "🃏 Картка №{id} дададзена.\n<b>{question}</b>",
        "en": "🃏 Card #{id} added.\n<b>{question}</b>",
    },
    "card.full": {
        "ru": "🃏 Уже {limit} карточек — это максимум. Удали лишние: <code>/card del 1</code>",
        "uk": "🃏 Уже {limit} карток — це максимум. Видали зайвыя: <code>/card del 1</code>",
        "be": "🃏 Ужо {limit} картак — гэта максімум. Выдалі лішнія: <code>/card del 1</code>",
        "en": "🃏 You already have {limit} cards, the maximum. Remove some: <code>/card del 1</code>",
    },
    "card.list": {
        "ru": "🃏 <b>Карточки ({count})</b>\n{items}\n\n<i>Открыть случайную: /card</i>",
        "uk": "🃏 <b>Картки ({count})</b>\n{items}\n\n<i>Відкрити випадкову: /card</i>",
        "be": "🃏 <b>Карткі ({count})</b>\n{items}\n\n<i>Адкрыць выпадковую: /card</i>",
        "en": "🃏 <b>Cards ({count})</b>\n{items}\n\n<i>Open a random one: /card</i>",
    },
    "card.item": {
        "ru": "<b>{id}.</b> {question}",
        "uk": "<b>{id}.</b> {question}",
        "be": "<b>{id}.</b> {question}",
        "en": "<b>{id}.</b> {question}",
    },
    "card.show": {
        "ru": "🃏 <b>Карточка №{id}</b>\n\n<b>{question}</b>\n\n<i>Подумай и нажми кнопку.</i>",
        "uk": "🃏 <b>Картка №{id}</b>\n\n<b>{question}</b>\n\n<i>Подумай і натисни кнопку.</i>",
        "be": "🃏 <b>Картка №{id}</b>\n\n<b>{question}</b>\n\n<i>Падумай і націсні кнопку.</i>",
        "en": "🃏 <b>Card #{id}</b>\n\n<b>{question}</b>\n\n<i>Think, then press the button.</i>",
    },
    "card.show_button": {
        "ru": "Показать ответ",
        "uk": "Показати відповідь",
        "be": "Паказаць адказ",
        "en": "Show answer",
    },
    "card.next_button": {
        "ru": "Ещё карточка",
        "uk": "Ще картка",
        "be": "Яшчэ картка",
        "en": "Another card",
    },
    "card.answer": {
        "ru": "✅ <b>Ответ:</b>\n{answer}",
        "uk": "✅ <b>Відповідь:</b>\n{answer}",
        "be": "✅ <b>Адказ:</b>\n{answer}",
        "en": "✅ <b>Answer:</b>\n{answer}",
    },
    "card.del_help": {
        "ru": "🃏 Напиши номер: <code>/card del 1</code>. Номера видно в <code>/cards</code>.",
        "uk": "🃏 Напиши номер: <code>/card del 1</code>. Номери видно в <code>/cards</code>.",
        "be": "🃏 Напішы нумар: <code>/card del 1</code>. Нумары відаць у <code>/cards</code>.",
        "en": "🃏 Send a number: <code>/card del 1</code>. Numbers are shown in <code>/cards</code>.",
    },
    "card.not_found": {
        "ru": "🃏 Карточки №{id} нет.",
        "uk": "🃏 Картки №{id} немає.",
        "be": "🃏 Карткі №{id} няма.",
        "en": "🃏 No card #{id}.",
    },
    "card.deleted": {
        "ru": "🗑 Карточка №{id} удалена.",
        "uk": "🗑 Картка №{id} видалена.",
        "be": "🗑 Картка №{id} выдалена.",
        "en": "🗑 Card #{id} deleted.",
    },
    "card.cleared": {
        "ru": "🧹 Все карточки удалены.",
        "uk": "🧹 Усі картки видалено.",
        "be": "🧹 Усе карткі выдалены.",
        "en": "🧹 All cards deleted.",
    },
    "card.need_both": {
        "ru": "🃏 Нужны вопрос и ответ через <code>|</code>: <code>/card add Вопрос | Ответ</code>",
        "uk": "🃏 Потрібні питання й відповідь через <code>|</code>: <code>/card add Питання | Відповідь</code>",
        "be": "🃏 Патрэбны пытанне і адказ праз <code>|</code>: <code>/card add Пытанне | Адказ</code>",
        "en": "🃏 Need both question and answer, separated by <code>|</code>: <code>/card add Question | Answer</code>",
    },
    "links.channels": {
        "ru": "🔎 Нашёл публичные каналы. Среди найденных сначала идут каналы с большим числом подписчиков:",
        "uk": "🔎 Знайшов публічні канали. Серед знайдених спочатку йдуть канали з більшою кількістю підписників:",
        "be": "🔎 Знайшоў публічныя каналы. Сярод знойдзеных спачатку ідуць каналы з большай колькасцю падпісчыкаў:",
        "en": "🔎 Here are public channels, ordered by subscriber count among the results found:",
    },
    "links.sites": {
        "ru": "🔎 Нашёл подходящие сайты:",
        "uk": "🔎 Знайшов відповідні сайти:",
        "be": "🔎 Знайшоў прыдатныя сайты:",
        "en": "🔎 Here are matching websites:",
    },
    "links.subs": {
        "ru": "около {count} подписчиков",
        "uk": "близько {count} підписників",
        "be": "каля {count} падпісчыкаў",
        "en": "about {count} subscribers",
    },
    "links.empty": {
        "ru": "Не удалось найти и проверить подходящие ссылки. Уточни тему или попробуй чуть позже — поиск бывает временно недоступен.",
        "uk": "Не вдалося знайти й перевірити відповідні посилання. Уточни тему або спробуй трохи пізніше — пошук інколи тимчасово недоступний.",
        "be": "Не ўдалося знайсці і праверыць прыдатныя спасылкі. Удакладні тэму або паспрабуй крыху пазней — пошук часам часова недаступны.",
        "en": "I couldn't find and verify matching links. Please narrow down the topic or try again later; search may be temporarily unavailable.",
    },
    "links.topic": {
        "ru": "На какую тему найти канал или сайт? Например: «дай популярный канал с новостями» или «где скачать Blender».",
        "uk": "На яку тему знайти канал або сайт? Наприклад: «порадь канал з новинами» або «де завантажити Blender».",
        "be": "На якую тэму знайсці канал або сайт? Напрыклад: «знайдзі канал з навінамі» або «дзе спампаваць Blender».",
        "en": "What topic should the channel or website cover? For example: “recommend a news channel” or “where to download Blender”.",
    },
    "err.unknown_command": {
        "ru": (
            "🤔 Такой команды я не знаю. Посмотри /help или /tools — "
            "а можно просто написать вопрос словами."
        ),
        "uk": (
            "🤔 Такої команди я не знаю. Подивись /help або /tools — "
            "а можна просто написати питання словами."
        ),
        "be": (
            "🤔 Такой каманды я не ведаю. Паглядзі /help або /tools — "
            "а можна проста напісаць пытанне словамі."
        ),
        "en": (
            "🤔 I don't know that command. Check /help or /tools — "
            "or simply ask your question in plain words."
        ),
    },
}


def normalize_lang(value: str | None, default: str = "ru") -> str:
    if not value:
        return default
    code = value.strip().lower().replace("_", "-")
    if code.startswith("uk") or code.startswith("ua"):
        return "uk"
    if code.startswith("be") or code.startswith("by"):
        return "be"
    if code.startswith("en"):
        return "en"
    if code.startswith("ru"):
        return "ru"
    return default


def t(language: str | None, key: str, **kwargs: object) -> str:
    """Перевод по ключу. Неизвестный язык/ключ -> русский, затем сам ключ."""
    code = normalize_lang(language)
    variants = TR.get(key, {})
    text = variants.get(code) or variants.get("ru") or key
    # Гейт подписки и growth передают старые единицы награды, как и настройки.
    if key in {"invite.welcome", "invite.joined"} and isinstance(kwargs.get("amount"), int):
        kwargs["amount"] = format_usd(kwargs["amount"] * REQUEST_CREDIT_CENTS)
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, IndexError):
            pass
    return text


_UK_MARKERS = set("іїєґІЇЄҐ")
_BE_MARKERS = set("ўЎ")
# Слова, по которым белорусский виден даже без буквы «ў».
_BE_WORDS = (
    "прывітан", "дапамажы", "заданн", "дзякуй", "калі ласка", "трэба",
    "гэта", "вельмі", "будзь", "разам", "сёння", "цяпер",
)


def detect_lang(text: str | None) -> str:
    """Язык сообщения: важно для ответов на английские/украинские задания."""
    if not text:
        return "ru"
    sample = text[:1000]
    latin = sum(1 for ch in sample if "a" <= ch.lower() <= "z")
    cyrillic = sum(1 for ch in sample if "а" <= ch.lower() <= "я" or ch.lower() in "ёіїєґў")
    if latin > cyrillic * 1.2:
        return "en"
    lowered = sample.lower()
    if any(ch in _BE_MARKERS for ch in sample) or any(
        word in lowered for word in _BE_WORDS
    ):
        return "be"
    if any(ch in _UK_MARKERS for ch in sample):
        return "uk"
    return "ru"


_WORD_RE = re.compile(r"[\w\u0400-\u04FF]+")


def is_english_task(text: str | None) -> bool:
    return detect_lang(text) == "en" and len(text or "") > 2


TR.update(
    {
        "help.support": {
            "ru": (
                "<b>Поддержка</b>\n"
                "<code>/support</code> \u2192 написать в поддержку: оплата, ошибки, доступ. "
                "Ответ придёт в личку.\n"
                "<code>/tickets</code> \u2192 твои обращения и их статус.\n"
                "<code>/paysupport</code> \u2192 что делать, если оплата не прошла.\n\n"
                "<b>В группе</b>\n"
                "Отвечаю, если написать <code>/ai вопрос</code>, ответить реплаем на моё "
                "сообщение, упомянуть @ или назвать меня «газява», «газик», «газировка».\n\n"
            ),
            "uk": (
                "<b>Підтримка</b>\n"
                "<code>/support</code> \u2192 написати в підтримку: оплата, помилки, доступ. "
                "Відповідь прийде в особисті.\n"
                "<code>/tickets</code> \u2192 твої звернення та їхній статус.\n"
                "<code>/paysupport</code> \u2192 що робити, якщо оплата не пройшла.\n\n"
                "<b>У групі</b>\n"
                "Відповідаю, якщо написати <code>/ai питання</code>, відповісти реплаєм на моє "
                "повідомлення, згадати @ або назвати мене «газява», «газик», «газировка».\n\n"
            ),
            "be": (
                "<b>Падтрымка</b>\n"
                "<code>/support</code> \u2192 напісаць у падтрымку: аплата, памылкі, доступ. "
                "Адказ прыйдзе ў асабістыя.\n"
                "<code>/tickets</code> \u2192 твае звароты і іхні статус.\n"
                "<code>/paysupport</code> \u2192 што рабіць, калі аплата не прайшла.\n\n"
                "<b>У групе</b>\n"
                "Адказваю, калі напісаць <code>/ai пытанне</code>, адказаць рэплаем на маё "
                "паведамленне, згадаць @ або назваць мяне «газява», «газік», «газіроўка».\n\n"
            ),
            "en": (
                "<b>Support</b>\n"
                "<code>/support</code> \u2192 contact support: payments, errors, access. "
                "The answer comes in DM.\n"
                "<code>/tickets</code> \u2192 your requests and their status.\n"
                "<code>/paysupport</code> \u2192 what to do if a payment failed.\n\n"
                "<b>In groups</b>\n"
                "I answer if you write <code>/ai question</code>, reply to my message, mention "
                "@ or call me \u201cgazyava\u201d, \u201cgazik\u201d, \u201cgazirovka\u201d.\n\n"
            ),
        },
    }
)
