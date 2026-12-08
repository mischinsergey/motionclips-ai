# MotionClips AI

Единая SaaS-платформа производства короткого и рекламного видео с помощью AI.
Реализуется по техническому заданию `docs/TZ_dump.txt` (ТЗ v0.2, 8 декабря 2026).

Два режима, одна платформа:

- **Repurpose Studio** — длинное видео → набор коротких вертикальных клипов с субтитрами и графикой.
- **Product Ad Studio** — товар и его реальные материалы → несколько рекламных роликов.

## Статус

| Этап | Содержание | Статус |
|---|---|---|
| Stage 0 | Каркас репозитория, зависимости, конфигурация, документация | готов |
| Stage 1 | Auth, Workspace, Project, BrandKit, миграции, тесты | готов |
| Stage 2 | Media Library, загрузка частями, валидация, FFprobe | готов (S3-драйвер ждёт реального бакета) |
| Stage 3 | Фоновая очередь, worker, повторы, отмена, прогресс (SSE) | готов |
| Stage 4 | Транскрипция: FFmpeg-аудио, локальный Whisper, word-level таймкоды | готов |
| Stage 5 | Поиск клипов: промпт, JSON Schema, кандидаты, оценки, валидация | готов |
| Stage 6 | Frontend: Next.js, i18n EN/RU, вход, Dashboard, страница проекта | готов |
| Stage 7 | Brand Kit, Media Library, signed URL с Range, редактор границ, плеер фрагмента | готов |
| Stage 8 | Auto Reframe: окно 9:16, путь лица, вертикальный превью-рендер | готов |
| Stage 9 | Motion Design Engine: композиция JSON, 4 пресета, ASS-субтитры, safe areas | готов |
| Stage 10 | Рендер 1080×1920, Export Center (API и UI), пакетный рендер, ZIP | готов |
| Stage 11 | Product Ad Studio: товар, факты, Truth Guard и экран Products | частично (без медиа) |
| Stage 12 | Ad Brief, 3 концепции, storyboard и рекламный цикл в UI | готов |
| Stage 13 | Рекламный ролик из storyboard, фото товара, TTS, экспорт 9:16 | готов |
| Stage 14 | Usage Ledger и экран Billing: резерв, списание, возврат при сбое | частично (без платежей) |
| Stage 15 | Аналитика событий, чек-лист публикации (AI/commercial disclosure) | частично |

Полный план мелких этапов — `docs/ROADMAP.md`. Соответствие критериям приёмки — `docs/ACCEPTANCE.md`. Архитектура — `docs/ARCHITECTURE.md`.
Решения по открытым вопросам ТЗ §25 — `docs/DECISIONS.md`.

## Что уже работает

- Регистрация по email и паролю, JWT access/refresh, закрытие аккаунта.
- Личное рабочее пространство и основной Brand Kit создаются автоматически при регистрации.
- Проверка владельца/workspace на каждом ресурсе: чужой ресурс отдаётся как `404`.
- CRUD проектов: создание, фильтры по workflow/статусу, переименование, архив, удаление.
- Brand Kit: цвета, шрифты, стиль субтитров, motion-пресет, глоссарий, признак основного.
- Media Library: загрузка частями (докачиваемая), валидация MIME и размера, безопасные имена
  объектов, FFprobe-метаданные, отказ для видео без аудиодорожки, удаление файлов.
- Фоновая очередь: задания в БД, отдельный worker, повторы с паузой, отмена, прогресс через
  Server-Sent Events, возврат зависших заданий в очередь.
- Транскрипция: извлечение аудио FFmpeg, локальный Whisper (без ключей и оплаты),
  word-level таймкоды, сегменты, автоопределение языка, ручная правка с сохранением
  исходного машинного текста.
- Поиск клипов: LLM-адаптер с детерминированным mock-анализатором, JSON Schema §5.5,
  границы по словам, проверка длительности, отбрасывание выдуманного текста и дублей,
  редакторская оценка с объяснением, ручные кандидаты и повторный анализ.
- Веб-интерфейс: вход и регистрация, Dashboard с фильтрами, создание проекта, загрузка файла
  с прогрессом, запуск анализа с потоковым прогрессом, транскрипт с правкой, карточки
  кандидатов, Brand Kit, Media Library, плеер фрагмента по таймкодам, пакетный выбор клипов,
  переключение языка EN/RU.
- Доступ к медиа через короткоживущие подписанные ссылки с поддержкой `Range` (`206`/`416`),
  чтобы плеер перематывал видео, не скачивая файл целиком.
- Motion Design: 4 пресета, composition JSON по §7.5, word-level ASS-субтитры с подсветкой
  активного слова (кириллица), safe areas с проверкой попадания текста в UI-зоны.
- Auto Reframe: окно 9:16 (center / manual / face follow), плавный путь с ограничением шага,
  вертикальный превью-рендер H.264 с проверкой размера по самому файлу.
- Единый формат ошибок с безопасным для пользователя сообщением.
- 233 теста + пять сквозных smoke-тестов (HTTP-контракт, загрузка видео, worker,
  распознавание речи EN/RU, полный цикл «речь → транскрипт → клипы»).

## Требования

- Windows с PowerShell 5.1+ (проект также запускается на Linux/macOS).
- Python 3.12 — виртуальное окружение уже создано в `.venv`.
- Node.js 20+ и pnpm — нужны для веб-интерфейса. Если Node нет в `PATH`, `scripts\dev.cmd`
  использует комплект рантайма DSH; можно указать свой путь через `NODE_EXE`.
- FFmpeg/FFprobe — нужны для метаданных и обработки видео. Если их нет в `PATH`, укажите
  абсолютные пути в `FFMPEG_BINARY` / `FFPROBE_BINARY`. При полном отсутствии FFprobe
  сервер переключается на детерминированную mock-пробу и пишет предупреждение в журнал
  (`MEDIA_PROBE_PROVIDER=auto`).

## Быстрый старт (одна команда)

```powershell
.\scripts\run-local.cmd
```

Скрипт применяет миграции, поднимает API, worker фоновых заданий и веб-интерфейс, затем
печатает адреса:

- интерфейс — http://127.0.0.1:3000
- API и Swagger — http://127.0.0.1:8000/docs
- логи — `backend\var\logs`

Первый запуск Next.js занимает до минуты (сборка страниц). Остановить всё:
`.\scripts\run-local.cmd -Stop`. Для production-режима интерфейса:
`.\scripts\run-local.cmd -BuildWeb` — соберёт и запустит уже собранное приложение.

## Быстрый старт (по шагам)

```powershell
# 1. Один раз: конфигурация
Copy-Item backend\.env.example backend\.env

# 2. Миграции базы данных (SQLite в backend\var\dev.db)
.\scripts\dev.cmd migrate

# 3. Запуск API
.\scripts\dev.cmd run

# 4. В отдельном терминале — worker фоновых заданий
.\scripts\dev.cmd worker

# 5. В третьем терминале: проверки контракта
.\scripts\dev.cmd smoke
.\scripts\dev.cmd smoke-media
.\scripts\dev.cmd smoke-worker
.\scripts\dev.cmd smoke-stt       # распознавание реальной речи локальной моделью
.\scripts\dev.cmd smoke-clips     # полный цикл: речь → транскрипт → кандидаты клипов

# Swagger: http://127.0.0.1:8000/docs
```

Веб-интерфейс (в четвёртом терминале):

```powershell
.\scripts\dev.cmd web-install     # один раз
.\scripts\dev.cmd web             # http://127.0.0.1:3000
.\scripts\dev.cmd web-build       # production-сборка
.\scripts\dev.cmd web-start       # запуск собранного приложения
```

`dev.cmd` сам находит Node.js: сначала в `PATH`, затем в комплекте DSH-рантайма, поэтому
глобально установленный Node не обязателен. Адрес backend задаётся в `frontend/.env.local`
(`NEXT_PUBLIC_API_BASE_URL`), по умолчанию `http://127.0.0.1:8000`.

Тесты и линтер:

```powershell
.\scripts\dev.cmd test    # pytest, все тесты
.\scripts\dev.cmd lint    # ruff check + format --check
```

`dev.cmd` — тонкая обёртка над `dev.ps1`: она запускает PowerShell с
`-ExecutionPolicy Bypass`, потому что на этой машине выполнение сценариев отключено
политикой Windows. Если политика разрешает сценарии, можно вызывать `.\scripts\dev.ps1`
напрямую.

## Структура репозитория

```
backend/
  app/
    adapters/      storage (local/s3), media probe (ffprobe/mock), stt (whisper/mock), llm, queue
    api/v1/        HTTP-контракт (auth, workspaces, projects, brand-kits, assets, jobs,
                   transcripts, clips)
    core/          config, security, errors, logging
    db/            SQLAlchemy 2.0 модели и сессии
    schemas/       Pydantic-схемы запросов/ответов
    services/      бизнес-логика, валидация, работа с заданиями, промпты
    worker/        обработчики заданий и процесс worker
  alembic/         миграции
  scripts/         служебные скрипты (smoke_*.py, make_speech_fixtures.py)
  tests/           pytest (включая аудиофикстуры с речью)
frontend/
  src/app/         маршруты App Router: login, register, dashboard, projects/new, projects/[id]
  src/components/  UI-примитивы в стиле shadcn/ui и экранные компоненты
  src/lib/         API-клиент, auth-контекст, i18n, SSE-ридер, форматирование
docs/
  TZ_dump.txt      полный текст ТЗ
  ROADMAP.md       мелкие этапы и статусы
  ARCHITECTURE.md  слои, потоки, инварианты
  DECISIONS.md     ADR по открытым вопросам ТЗ
  API.md           фактический контракт API
  ACCEPTANCE.md    соответствие критериям приёмки ТЗ §20
  HANDOFF.md       как продолжить работу: проверка, первые шаги, карта файлов
scripts/dev.ps1    единая точка входа для разработки на Windows
scripts/dev.cmd    обёртка, работающая при отключённой политике выполнения скриптов
```

## Анализ клипов и LLM

Подключён реальный провайдер: **DeepSeek** (`deepseek-chat`) через `openai_compatible`.
Ключ хранится только в `backend/.env`; `.env.example` содержит пример без ключа.
Тесты всегда работают на `mock`, чтобы не тратить деньги на API.

По умолчанию `LLM_PROVIDER=mock` — детерминированный анализатор, который режет транскрипт
по границам сегментов. Он проверяет весь пайплайн и формат результата, но не качество
редакторского отбора: это работа реальной модели.

Для живого анализа:

```ini
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.openai.com/v1   # или http://localhost:11434/v1 для Ollama
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=...
PROVIDER_LIVE_MODE=true                  # предохранитель: без него вызова не будет
```

Один адаптер покрывает OpenAI, OpenRouter, LM Studio и Ollama — у них общий контракт
`/chat/completions`. Ответ обязан соответствовать JSON Schema из
`app/services/prompts/clip_analysis.py`; всё, что не прошло проверку §5.5, отбрасывается
или исправляется сервисом, а не сохраняется «как пришло».

## Speech-to-Text

По умолчанию в тестах и в примерах конфигурации стоит `STT_PROVIDER=mock` — детерминированная
заглушка без модели. Для реального распознавания переключите:

```ini
STT_PROVIDER=faster_whisper
STT_MODEL_SIZE=tiny      # tiny / base / small / medium / large-v3
STT_DEVICE=cpu
STT_COMPUTE_TYPE=int8
```

Локальная модель не требует ключей и не тарифицируется за минуты. Веса скачиваются один раз
при первом запуске (`tiny` ≈ 75 МБ) в кэш HuggingFace; каталог с весами можно указать
в `STT_MODEL_PATH`, чтобы работать без сети.

Замер на этой машине (CPU, `tiny`): ~0,5 с распознавания на 10 с аудио после загрузки модели.

Аудиофикстуры с настоящей речью для тестов создаются системным синтезатором Windows:

```powershell
.\.venv\Scripts\python.exe backend\scripts\make_speech_fixtures.py
```

Скрипт создаёт `tests/fixtures/speech_en.wav` и `speech_ru.wav` (голоса en-US и ru-RU).

## Конфигурация
Все параметры — через переменные окружения или `backend/.env`; пример со значениями
по умолчанию — `backend/.env.example`. Секреты в репозиторий не попадают.

Ключевые значения по умолчанию (осознанно выбраны для локальной разработки, см. `docs/DECISIONS.md`):

| Параметр | Значение |
|---|---|
| `DATABASE_URL` | `sqlite+pysqlite:///./var/dev.db` (целевая СУБД — PostgreSQL) |
| `STORAGE_BACKEND` | `local` (целевое — S3/R2) |
| `QUEUE_BACKEND` | `memory` (целевое — Redis) |
| `LLM_PROVIDER` / `STT_PROVIDER` / `TTS_PROVIDER` | `mock` |
| `PROVIDER_LIVE_MODE` | `false` — реальные платные вызовы запрещены |
| `UPLOAD_MAX_DURATION_MINUTES` / `UPLOAD_MAX_SIZE_MB` | `60` / `1024` |

## Правила разработки

Из ТЗ §24, соблюдаются на каждом этапе: описать план изменений, не переписывать модули без
причины, добавлять миграции БД, покрывать критичное тестами, фиксировать API-контракт,
обрабатывать ошибки, не хранить ключи в коде, не вызывать платные API без test mode,
обновлять README и `.env.example`, не считать этап завершённым без сквозного теста.
