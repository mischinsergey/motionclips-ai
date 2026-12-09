# Архитектура MotionClips AI

Основано на ТЗ §10. Один backend-приложение с модулями и отдельными worker-процессами
(ТЗ §10.2 прямо запрещает преждевременно строить микросервисы).

```
                    ┌────────────────────────────────────────────┐
   .mp4/.mov        │  frontend/  Next.js + TypeScript + Tailwind │
              ───►  │  App Router, shadcn/ui, i18n EN/RU          │
                    └───────────────┬────────────────────────────┘
                                    │ REST /api/v1 (JWT)
                    ┌───────────────▼────────────────────────────┐
                    │  backend/app  FastAPI (sync HTTP, async jobs)│
                    │  ┌──────────┬──────────┬──────────────────┐ │
                    │  │ api/v1   │ services │ db (SQLAlchemy)  │ │
                    │  └──────────┴────┬─────┴──────────────────┘ │
                    │        adapters: storage / stt / llm / tts  │
                    │                 / render / queue            │
                    └───────┬───────────────────┬────────────────┘
                            │ enqueue           │ SQL
              ┌─────────────▼──────┐   ┌────────▼─────────┐
              │ worker (отдельный  │   │ PostgreSQL (dev: │
              │ процесс)           │   │ SQLite)          │
              │ jobs: ffprobe,     │   └──────────────────┘
              │ stt, clip-analysis,│
              │ render, zip, ttl   │   ┌──────────────────┐
              └─────────┬──────────┘   │ Redis (dev:      │
                        │              │ memory broker)   │
              ┌─────────▼──────────┐   └──────────────────┘
              │ storage: local|s3  │
              └────────────────────┘
```

## Слои backend

| Слой | Каталог | Ответственность |
|---|---|---|
| API | `backend/app/api/v1/` | HTTP-контракт, авторизация, валидация входа, коды ошибок |
| Схемы | `backend/app/schemas/` | Pydantic-модели запросов/ответов (контракт зафиксирован) |
| Сервисы | `backend/app/services/` | Бизнес-логика, не знает про HTTP |
| Модели | `backend/app/db/models/` | SQLAlchemy 2.0, миграции Alembic |
| Адаптеры | `backend/app/adapters/` | Провайдеры: storage, stt, llm, tts, render, queue |
| Worker | `backend/app/worker/` | Фоновые задачи и handlers |
| Ядро | `backend/app/core/` | config, security, errors, logging |

Правила: бизнес-логика не дублируется между Next.js BFF и FastAPI (ТЗ §10.1); адаптеры
позволяют заменить провайдера без изменения бизнес-логики (ТЗ §10.1, §11.1).

## Потоки

**Repurpose Studio** (ТЗ §2.4):
`upload → ffprobe → extract audio → STT (segments+words) → clip analysis (LLM, JSON Schema)
→ candidates → editor → crop/reframe → edit plan (cut pauses/fillers, punch zooms)
→ key moments (LLM) → Remotion overlay (captions, hook, callouts) → FFmpeg (trim/concat,
zoompan, overlay, loudnorm) → Export Center`

Монтаж клипа описан в README, раздел «Как монтируется клип». Product Ad Studio удалён
9 декабря 2026 года.

## Ключевые инварианты

1. **Tenant isolation.** Каждый ресурс проверяется на `workspace_id` владельца; чужой ресурс
   отдаётся как `404`, а не `403`, чтобы не подтверждать существование.
2. **Асинхронность.** Ни один HTTP-запрос не ждёт AI/рендер (ТЗ §17.2). Всё длительное — `Job`.
3. **Идемпотентность.** У критичных задач есть `idempotency_key`; повторный запуск не создаёт
   дубль результата и не списывает кредиты дважды (ТЗ §10.3, §11.3).
4. **Деньги до работы.** Оценка кредитов, резерв, затем списание факта и возврат при сбое.
5. **Правдивость.** Неподтверждённый claim не попадает в финальный сценарий и рендер.
6. **Ошибки двух уровней.** `error_code` + `user_safe_error_message` для пользователя,
   `internal_error_details` только в логах (ТЗ §10.3).

## Стек и текущие значения по умолчанию

| Компонент | Целевой | Локально сейчас |
|---|---|---|
| API | FastAPI (Python 3.12) | то же |
| БД | PostgreSQL | SQLite (`var/dev.db`) |
| Очередь | Redis + worker | in-memory + worker |
| Storage | S3/R2, signed URLs | локальный диск `var/storage` |
| AI | реальные провайдеры через адаптеры | `mock`-провайдеры |
| Render | FFmpeg + ASS/PNG оверлеи | то же |
| Frontend | Next.js 15 + TS + Tailwind + shadcn/ui | подключается на Stage 6 |

Подробности и границы меняемости: `docs/DECISIONS.md`.

## API-контракт

Базовый префикс `/api/v1`. Полный перечень из ТЗ §12 реализуется по этапам; фактический
контракт этапа фиксируется в `docs/API.md` и покрывается тестами.
