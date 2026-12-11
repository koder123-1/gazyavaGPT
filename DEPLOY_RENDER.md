# gazyavaGPT в облаке: Render + Supabase

Бот работает 24/7, компьютер можно выключать. Локальный `.env` больше не нужен:
секреты лежат в Render, данные — в Supabase Postgres.

## Что уже развёрнуто

| Что | Где |
|---|---|
| Код | https://github.com/koder123-1/gazyavaGPT (публичный, без секретов) |
| Бот | https://gazyava-gpt.onrender.com (`/health` → `{"status":"ok","db":"up"}`) |
| База | Supabase, проект `gazyava-gpt`, регион Stockholm (`eu-north-1`) |
| Webhook | `https://gazyava-gpt.onrender.com/webhook` |
| Keep-alive | GitHub Actions `.github/workflows/keepalive.yml`, ping каждые 5 минут |

Render free: 512 МБ RAM, засыпает после 15 минут без запросов. Keep-alive не даёт
ему заснуть; первый запрос после ручного рестарта всё равно может идти ~40–60 секунд.

## Почему Supabase, а не Neon

Neon отдаёт «Access Blocked in Your Region» для этого IP. Supabase открывается,
даёт бесплатный Postgres 500 МБ и пулер для IPv4. Проект создан в Стокгольме.

Подключение идёт через **Session pooler**:

```
postgresql://postgres.<ref>:<password>@aws-1-eu-north-1.pooler.supabase.com:5432/postgres?sslmode=require
```

`store.py` умеет Supabase-пулер: убирает `sslmode` из DSN, включает SSL и отключает
проверку CA (у пулера самоподписанный сертификат — как `sslmode=require` в libpq).

## Переменные Render

Заданы в сервисе (Environment), в git не попадают:

- `BOT_TOKEN`, `REFORMBOSS_API_KEY`, `COARENA_API_KEY`
- `DATABASE_URL` — строка Supabase Session pooler
- `OWNER_ID` — основной владелец; `ADMIN_IDS` — администраторы
- `OWNER_IDS` — дополнительные владельцы через запятую, по умолчанию пусто
- `WEBHOOK_SECRET` — сгенерирован Render
- `AI_PROVIDER=reformboss`, `AI_MODEL=deepseek-v4.1-flash-1017`
- `AI_MODELS` — каталог из `models.py`
- `IMAGE_PROVIDER=reformboss`, `IMAGE_MODEL=rh-gpt-image-2-5`
- `IMAGE_MODELS` — цепочка картинок по порядку (`rh-gpt-image-2-5,rh-gpt-image-2-6,…`)
- `DAILY_LIMIT` и `IMAGE_DAILY_LIMIT` устарели: действует внутренний USD-баланс
- `DEBUG_COMMAND_SECRET` — секрет для `/debug <секрет>` (по умолчанию `gazyava-debug`)
- язык, размеры файлов и контекста
- `STAR_PACKAGES=50:3,150:8,300:14`, `STAR_RATE=10` — суммы в центах, например $0.50 за 3 Stars
- `INVITE_REWARD=2500`, `INVITED_REWARD=3` — $25.00 пригласившему и $0.03 другу после подтверждения приглашения
- `REFERRAL_IP_HEADER` — по умолчанию пусто; допустимо `cf-connecting-ip` после проверки перезаписи доверенным прокси
- `REQUIRED_CHANNEL=gazyavaGPT`, `REQUIRED_CHANNEL_URL=https://t.me/gazyavaGPT`

Чтобы добавить владельца, сохраните `OWNER_ID` и добавьте его числовой Telegram ID
в `OWNER_IDS` через запятую вместе с уже имеющимися дополнительными владельцами.
Пример формата: `OWNER_IDS=987654321,112233445`. Допустимы только положительные
числовые ID не больше `9223372036854775807`, без `@username`.
Все владельцы имеют одинаковые полные права; их нельзя понизить или забанить
через админ-панель. Владение задаётся только конфигурацией развёртывания,
а не ролями в БД или кнопками бота и Mini App. После изменения перезапустите сервис.
Без `OWNER_IDS` список дополнительных владельцев пустой. В `render.yaml`
задано `sync: false`: фактический список хранится в Environment и не сбрасывается
при синхронизации Blueprint.
Через API меняйте только этот ключ:
`PUT /v1/services/<id>/env-vars/OWNER_IDS` с телом `{"value":"987654321,112233445"}`,
включив в значение всех дополнительных владельцев.

Настройки канала, тарифов и курса можно менять из бота: `/admin → ⚙️ Настройки`.
При обновлении существующего сервиса отдельно проверьте `INVITE_REWARD`: старое
значение `5` в Environment переопределяет новый дефолт. Установите `2500` в
дашборде либо обновите только этот ключ через
`PUT /v1/services/<id>/env-vars/INVITE_REWARD` с телом `{"value":"2500"}`.
Через API `PUT /v1/services/<id>/env-vars` отправляйте **полный** список переменных —
этот запрос заменяет все значения сразу.

При запуске версия с кошельком создаёт `credit_wallets` и `credit_reservations`.
Каждый пользователь получает $50.00 один раз, старые бонусные запросы/генерации
конвертируются по $0.01/$0.10 и добавляются сверху. Повторный деплой не выдаёт
стартовый грант заново. `payments.credit_cents` сохраняет зачисленную сумму;
история и счётчики активности сохраняются. Дополнительные ключи не нужны.

Реферальные бонусы активируются после открытия кабинета обоими участниками в
Telegram. У бота нет IP пользователя в апдейтах. До подтверждения адресов
бонусы ожидают; общий IP или другой аккаунт на IP за последние 24 часа —
удержание бонусов для проверки и предупреждение, без автоматического бана.
Совместное Wi-Fi-подключение само по себе не доказывает злоупотребление.

Перед включением IP-проверки сравните адрес на входе приложения при обычном
HTTPS-запросе и запросах с подставленными `CF-Connecting-IP` и `X-Forwarded-For`.
Диагностика должна быть защищена секретом. Только если подтверждено, что прокси
перезаписывает `CF-Connecting-IP` настоящим адресом клиента, задайте
`REFERRAL_IP_HEADER=cf-connecting-ip`. Произвольный `X-Forwarded-For` не подходит;
остальные значения настройки безопасно игнорируются. Пустое значение не доверяет
IP-заголовкам; если адрес нельзя подтвердить, начисление остаётся в ожидании.
Хранится HMAC IP с ключом из `BOT_TOKEN` в течение 30 дней, время — UTC; сырые
адреса в БД не записываются. Обычный доступ к боту сохраняется.

Офлайн-проверки: `python -B -m unittest discover -s tests -v`.
Проверка списка владельцев в Mini App: `node tests/test_owners_ui.cjs`.
SQL-проверки при наличии тестовой БД: задать `TEST_DATABASE_URL` и запустить
`python -B -m unittest discover -s tests -p test_wallet_postgres.py -v`.
Они создают отдельную схему в транзакции и откатывают её после каждого теста.

## Обновление кода

```powershell
cd D:\tg-bot-render
git add -A
git commit -m "что изменилось"
git push
```

Дальше вручную запустить деплой (для публичного репозитория авто-деплой по пушу
может не срабатывать):

```powershell
# ключ Render API лежит в файле, в чат его выводить нельзя
$key = (Get-Content "C:\Users\asus\AppData\Local\Temp\opencode-browser-5TMQsY\0\render_api_key.txt" -Raw).Trim()
$h = @{ Authorization = "Bearer $key"; Accept = "application/json" }
Invoke-RestMethod -Method Post -Headers $h -ContentType "application/json" `
  -Uri "https://api.render.com/v1/services/srv-dbstd9m7bikc73ceib5g/deploys" `
  -Body '{"clearCache":"do_not_clear"}'
```

Или в дашборде Render: сервис `gazyava-gpt` → **Manual Deploy → Deploy latest commit**.

## Проверка после деплоя

0. **Подписка на канал.** Бот требует подписку на канал, заданный в
   `/admin → ⚙️ Настройки → ✏️ Канал подписки` (по умолчанию https://t.me/gazyavaGPT).
   Канал и ссылку можно менять там без рестарта; `off` отключает гейт.
   Чтобы Telegram разрешил проверку, добавь **@gazyavagptbot** в администраторы
   канала: канал → «Управление» → «Администраторы» → «Добавить администратора».
   Без этого `getChatMember` отвечает `member list is inaccessible`, и бот
   (чтобы не запереть всех) пропускает пользователей, а владельцу пишет
   предупреждение. Проверка кешируется на 45 секунд; после смены канала в админке
   кеш сбрасывается сам.
1. `https://gazyava-gpt.onrender.com/health` → `{"status":"ok","db":"up"}`.
2. В Telegram: `/start` — короткое приветствие и постоянное меню; дальше пользуйся кнопками или командами. Проверь `/buy`, `/model` и `/admin → ⚙️ Настройки`.
   С аккаунта каждого владельца проверьте полный доступ к админке. В Mini App →
   «Админ» → «Роли» должны быть все ID из `OWNER_ID` и `OWNER_IDS` с ролью «Владелец».
   В `/invite` и кабинете → «Друзья» должна быть награда $25.00. Проверьте
   ожидающий бонус до открытия кабинета обоими и статусы после проверки IP.
   Общая сеть должна показывать предупреждение и удержание бонуса без бана.
3. Если бот молчит — `getWebhookInfo` и логи Render:
   - `401` — неверный `BOT_TOKEN`;
   - `409 Conflict` — где-то остался локальный polling, останови его;
   - `db: down` — проверь `DATABASE_URL`.

## Локальный запуск (для отладки)

Локальный polling и облачный webhook одновременно работать не могут: Telegram
отдаёт апдейты только одному способу. Перед локальным запуском удали webhook:

```powershell
.\.venv\Scripts\python.exe -u bot.py
```

Без `RENDER_EXTERNAL_URL` бот сам вызовет `delete_webhook` и перейдёт в polling.
После отладки снова задеплой облако, чтобы вернуть webhook.
