# 📚 СибГИУ Расписание Бот

Telegram-бот для студентов Сибирского государственного индустриального университета (СибГИУ, г. Новокузнецк).
Позволяет быстро узнать расписание занятий, найти пары по преподавателю и получать уведомления за 15 минут до начала занятия.

---

## Возможности

### Для студентов
- 📅 Расписание на **сегодня** и **завтра**
- 📆 Расписание на **всю неделю** с учётом чётности
- 🗓 Расписание на **конкретный день недели**
- 👨‍🏫 Поиск всех занятий **по фамилии преподавателя**
- 🗣 **Свободный текст** — просто напишите «что у нас в среду?» или «расписание Иванова»
- 🔔 **Уведомления за 15 минут** до начала каждой пары (можно отключить)

### Для администратора
- 🔐 Вход по паролю через `/admin`
- ➕ Добавление новых записей расписания
- ✏️ Редактирование существующих записей
- 🗑 Удаление записей
- 📋 Просмотр расписания по группам

---

## Технологии

| Компонент | Технология |
|-----------|-----------|
| Язык | Python 3.11+ |
| Telegram | aiogram 3 |
| AI (NLP) | Claude Haiku (claude-haiku-4-5-20251001) |
| База данных | PostgreSQL + SQLAlchemy (async) |
| Уведомления | APScheduler |
| Часовой пояс | Asia/Novokuznetsk (UTC+7) |

---

## Установка и запуск

### Требования

- Python 3.11+
- PostgreSQL 14+
- Telegram Bot Token (получить у [@BotFather](https://t.me/BotFather))
- API-ключ Claude (https://console.anthropic.com)

### Шаг 1 — Клонирование и установка зависимостей

```bash
cd sibsiu_bot
pip install -r requirements.txt
```

### Шаг 2 — Настройка .env

Скопируйте пример конфигурации и заполните:

```bash
cp .env.example .env
```

Откройте `.env` и укажите:

```env
TELEGRAM_BOT_TOKEN=ваш_токен_от_BotFather
ANTHROPIC_API_KEY=ваш_ключ_от_anthropic
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/sibsiu_bot
ADMIN_PASSWORD=ваш_надёжный_пароль
TIMEZONE=Asia/Novokuznetsk
LOG_LEVEL=INFO
```

### Шаг 3 — Создание базы данных PostgreSQL

```bash
# Подключитесь к PostgreSQL
psql -U postgres

# Создайте базу данных и пользователя
CREATE DATABASE sibsiu_bot;
CREATE USER sibsiu_user WITH PASSWORD 'ваш_пароль';
GRANT ALL PRIVILEGES ON DATABASE sibsiu_bot TO sibsiu_user;
\q
```

### Шаг 4 — Загрузка тестовых данных

```bash
python -m seed.seed_data
```

Скрипт создаст:
- **28 учебных групп** из 5 институтов СибГИУ (АСИ, ИГДиГ, ИИАС, ИММ, ИПИТ, ИФКЗиС)
- **15 преподавателей**
- **Полное расписание на неделю** для каждой группы
- Реальные аудитории (корпуса Г, М, ГТ, П, БТЛ)

### Шаг 5 — Запуск бота

```bash
python bot.py
```

---

## Использование

### Основные команды

| Команда | Описание |
|---------|----------|
| `/start` | Начало работы / выбор группы |
| `/today` | Расписание на сегодня |
| `/tomorrow` | Расписание на завтра |
| `/week` | Расписание на всю неделю |
| `/teacher` | Поиск занятий по преподавателю |
| `/notifications` | Управление уведомлениями |
| `/groups` | Список всех групп |
| `/help` | Справка |
| `/admin` | Режим администратора |

### Свободный текст (примеры)

```
Что сегодня?
Расписание на завтра
Что в пятницу?
Расписание Иванова
Пары на этой неделе
Включи уведомления
```

### Режим администратора

1. Напишите `/admin`
2. Введите пароль из `.env` (`ADMIN_PASSWORD`)
3. Используйте кнопки: добавить/изменить/удалить пару

---

## Структура расписания СибГИУ

### Время занятий

| № пары | Смена | Начало | Конец |
|--------|-------|--------|-------|
| 1 | I | 08:30 | 09:50 |
| 2 | I | 10:00 | 11:30 |
| 3 | I | 12:00 | 13:30 |
| 4 | II | 13:50 | 15:20 |
| 5 | II | 15:30 | 17:00 |
| 6 | II | 17:10 | 18:40 |
| 7 | III | 18:00 | 19:30 |
| 8 | III | 19:35 | 21:05 |

### Корпуса

| Код | Название |
|-----|----------|
| Г | Главный корпус |
| М | Металлургический корпус |
| ГТ | Горно-технологический корпус |
| П | Блок поточных аудиторий |
| БТЛ | Блок тяжёлых лабораторий |

---

## Деплой на Railway

### 1. Подготовьте репозиторий

```bash
git init
git add .
git commit -m "Первый коммит — бот расписания СибГИУ"
```

### 2. Установите Railway CLI

```bash
npm install -g @railway/cli
railway login
```

### 3. Создайте проект на Railway

```bash
railway init
railway add postgresql
```

### 4. Добавьте переменные окружения

В панели Railway (или через CLI) добавьте все переменные из `.env`:

```bash
railway variables set TELEGRAM_BOT_TOKEN=...
railway variables set ANTHROPIC_API_KEY=...
railway variables set ADMIN_PASSWORD=...
railway variables set TIMEZONE=Asia/Novokuznetsk
railway variables set LOG_LEVEL=INFO
```

> `DATABASE_URL` Railway подставит автоматически из сервиса PostgreSQL.

### 5. Создайте Procfile

```bash
echo "worker: python bot.py" > Procfile
```

### 6. Задеплойте

```bash
railway up
```

### 7. Загрузите тестовые данные

```bash
railway run python -m seed.seed_data
```

### 8. Проверьте логи

```bash
railway logs
```

---

## Разработка

### Структура проекта

```
sibsiu_bot/
├── bot.py                    # Точка входа
├── config.py                 # Настройки из .env
├── requirements.txt
├── .env.example
├── database/
│   ├── models.py             # SQLAlchemy модели
│   └── connection.py         # Подключение к БД
├── handlers/
│   ├── start.py              # /start, выбор группы
│   ├── schedule.py           # Команды расписания
│   ├── notifications.py      # Управление уведомлениями
│   ├── admin.py              # Режим администратора
│   └── nlp.py                # Свободный текст (Claude AI)
├── services/
│   ├── schedule_service.py   # Бизнес-логика расписания
│   ├── notification_service.py  # APScheduler уведомления
│   └── ai_service.py         # Интеграция с Claude API
├── utils/
│   └── formatters.py         # Форматирование для Telegram
└── seed/
    └── seed_data.py          # Тестовые данные
```

### Добавление новых групп

Отредактируйте список `GROUPS` в `seed/seed_data.py` и запустите скрипт повторно.

---

## Лицензия

MIT

---

*Бот создан для студентов СибГИУ. Данные о расписании актуальны для семестра 2025-2026.*
