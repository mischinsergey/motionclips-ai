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
| Stage 2 | Media Library, signed/multipart upload, FFprobe | следующий |

Полный план мелких этапов — `docs/ROADMAP.md`. Архитектура — `docs/ARCHITECTURE.md`.
Решения по открытым вопросам ТЗ §25 — `docs/DECISIONS.md`.

## Что уже работает

- Регистрация по email и паролю, JWT access/refresh, закрытие аккаунта.
- Личное рабочее пространство и основной Brand Kit создаются автоматически при регистрации.
- Проверка владельца/workspace на каждом ресурсе: чужой ресурс отдаётся как `404`.
- CRUD проектов: создание, фильтры по workflow/статусу, переименование, архив, удаление.
- Brand Kit: цвета, шрифты, стиль субтитров, motion-пресет, глоссарий, признак основного.
- Единый формат ошибок с безопасным для пользователя сообщением.
- 27 автотестов + сквозной HTTP smoke-тест.

## Требования

- Windows с PowerShell 5.1+ (проект также запускается на Linux/macOS).
- Python 3.12 — виртуальное окружение уже создано в `.venv`.
- Node.js 20+ — понадобится с Stage 6 (frontend).
- FFmpeg — понадобится с Stage 4 (извлечение аудио, метаданные, рендер).

## Быстрый старт

```powershell
# 1. Один раз: конфигурация
Copy-Item backend\.env.example backend\.env

# 2. Миграции базы данных (SQLite в backend\var\dev.db)
.\scripts\dev.cmd migrate

# 3. Запуск API
.\scripts\dev.cmd run

# 4. В другом терминале: проверка контракта
.\scripts\dev.cmd smoke

# Swagger: http://127.0.0.1:8000/docs
```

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
    api/v1/        HTTP-контракт (auth, workspaces, projects, brand-kits, health)
    core/          config, security, errors, logging
    db/            SQLAlchemy 2.0 модели и сессии
    schemas/       Pydantic-схемы запросов/ответов
    services/      бизнес-логика и проверки доступа
  alembic/         миграции
  scripts/         служебные скрипты (smoke_http.py)
  tests/           pytest
docs/
  TZ_dump.txt      полный текст ТЗ
  ROADMAP.md       мелкие этапы и статусы
  ARCHITECTURE.md  слои, потоки, инварианты
  DECISIONS.md     ADR по открытым вопросам ТЗ
  API.md           фактический контракт API
scripts/dev.ps1    единая точка входа для разработки на Windows
```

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
