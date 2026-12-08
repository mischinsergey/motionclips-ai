# MotionClips AI — план реализации (мелкие этапы)

Источник требований: `docs/TZ_dump.txt` (полный текст ТЗ v0.2, 8 декабря 2026).
ТЗ делит работу на Phase 0–5. Ниже эти фазы разбиты на **мелкие вертикальные этапы**:
каждый этап заканчивается работающим приложением, тестами и демонстрацией, как требует
раздел 24 ТЗ («Работать небольшими вертикальными этапами»).

Легенда статуса: `[ ]` не начат, `[~]` в работе, `[x]` готов и проверен.

---

## Stage 0 — Фундамент репозитория и решения (Phase 0)

- [x] Аудит окружения: Windows, Python 3.12 (bundled), Node 24 (bundled), pip/npm доступны.
- [x] Зафиксировать план этапов (`docs/ROADMAP.md`).
- [x] Зафиксировать архитектурные решения и значения по умолчанию для открытых вопросов ТЗ §25 (`docs/DECISIONS.md`).
- [x] Каркас репозитория: `backend/`, `frontend/` (позже), `docs/`.
- [x] Виртуальное окружение Python + зафиксированные зависимости (`backend/requirements*.txt`).
- [x] `.env.example`, `.gitignore`, README с локальной инструкцией запуска.
- [x] Тесты запускаются (`pytest`) — каркас зелёный.

**Демо:** `pytest` зелёный, `uvicorn app.main:app` отдаёт `/health`.

## Stage 1 — Ядро backend: auth, Workspace, Project, BrandKit (Phase 1)

- [x] Конфигурация через env (`pydantic-settings`), без секретов в коде.
- [x] SQLAlchemy 2.0 модели: `User`, `Workspace`, `WorkspaceMember`, `Project`, `BrandKit`.
- [x] Alembic + первая миграция (SQLite для разработки, PostgreSQL целевой).
- [x] Регистрация по email + пароль (bcrypt), JWT access/refresh, `/auth/me`.
- [x] Подтверждение email — заглушка с токеном в консоль (провайдер почты позже).
- [x] Проверка владельца/workspace на каждом ресурсе (tenant isolation).
- [x] CRUD: workspaces, projects (rename/archive/delete), brand-kits.
- [x] Тесты: регистрация, логин, изоляция проектов между пользователями, RBAC.

**Демо:** через HTTP-клиент: регистрация → workspace → проект → brand kit → чужой юзер получает 404.

## Stage 2 — Media Library и загрузка файлов (Phase 1) — готов

- [x] Абстракция хранилища: `local` (dev) и `s3` (R2/S3) драйверы, приватные ключи, проверка пути.
- [x] `POST /assets/upload/initiate` → цели загрузки, `POST /assets/upload/complete` → проверка.
- [x] Докачиваемая загрузка частями: части принимаются идемпотентно по номеру, сборка на сервере.
- [x] Валидация MIME по типу ресурса, размера, расширения, безопасного имени, числа частей.
- [x] FFprobe-метаданные (duration, w/h, fps, codecs, число аудиодорожек), отказ без аудио.
- [x] Таблица `MediaAsset` + сессии и части загрузки; привязка к workspace/project; удаление файла.
- [x] Тесты: 87 в наборе (включая multipart, отказы, path traversal, интеграцию с реальным FFprobe).

**Демо:** `scripts/smoke_media.py` генерирует видео настоящим FFmpeg, грузит его двумя частями
и получает `ready` с метаданными 1280×720 / 15 000 ms / 30 fps / 1 аудиодорожка.

**Осознанные ограничения этапа (вынесены в Stage 2.1):**
- [ ] Квоты workspace по объёму хранилища (ТЗ §11.4) — сейчас ограничен только размер одного файла.
- [ ] S3-драйвер реализован, но не проверен на реальном бакете: нужен доступ к R2/S3 и прогон
      прямой загрузки по presigned URL. Локальный драйвер проверен сквозным тестом.
- [ ] Прямая загрузка в S3 одним PUT (до 5 ГБ) вместо серверной сборки частей — включается
      вместе с бакетом; интерфейс `supports_direct_upload` для этого уже есть.

## Stage 3 — Фоновая очередь и job-модель (Phase 1) — готов

- [x] Таблица `Job` со всеми полями §10.3: статус, прогресс, попытки, `error_code`,
      `user_safe_error_message`, `internal_error_details`, временные метки, worker_id.
- [x] Очередь на атомарном захвате задания (`UPDATE … RETURNING`), работает на SQLite и
      PostgreSQL без Redis; протокол `Queue` оставляет точку замены (ADR-012).
- [x] Worker отдельным процессом: `python -m app.worker`, `--once`, `--max-jobs`.
- [x] Повторы с экспоненциальной паузой; неповторяемые ошибки падают сразу.
- [x] Идемпотентность по ключу; состояние переживает перезапуск worker.
- [x] Возврат зависших заданий в очередь по таймауту блокировки.
- [x] `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/cancel`, поток прогресса
      `GET /jobs/{id}/events` (Server-Sent Events).
- [x] Два реальных обработчика: `media.probe_asset` (перечитать метаданные) и
      `uploads.cleanup_expired` (освободить брошенные загрузки).
- [x] Тесты: 107 в наборе (захват одним worker, повторы, отмена, изоляция, SSE, ошибки).

**Демо:** `scripts/smoke_worker.py` при запущенных API и worker загружает настоящее видео,
ставит задание и получает поток `0% queued → 100% succeeded` с метаданными в результате.

**Осознанные ограничения этапа:**
- [ ] Redis-брокер не реализован: `QUEUE_BACKEND=redis` поднимает понятную ошибку. Для MVP
      хватает очереди на БД; интерфейс для замены готов.
- [ ] Нет приоритетов заданий и ограничения параллелизма на уровне очереди — параллельность
      регулируется числом процессов worker (`RENDER_MAX_PARALLEL_JOBS` появится с рендером).
- [ ] Уборка по срокам хранения (ADR-005) пока не поставлена в расписание — появится вместе
      с cron-постановкой задач.

## Stage 4 — Транскрипция (Phase 1) — готов

- [x] Извлечение аудио (FFmpeg): моно 16 кГц PCM, нормализованный временный файл.
- [x] STT-адаптер: протокол `SttProvider`, `mock` (детерминированный) и `faster_whisper`
      (локальная модель, без внешних API и оплаты за минуты).
- [x] Word-level таймкоды, сегменты с confidence, автоопределение языка, diarization-хук
      (`speaker_id` есть в схеме).
- [x] Модели `Transcript`, `TranscriptSegment`, `TranscriptWord`; версионирование: каждая
      повторная обработка создаёт новую версию, старые не затираются.
- [x] Исходный машинный текст хранится отдельно от исправленного (`original_text` + `is_edited`).
- [x] `POST /projects/{id}/repurpose/analyze` → задание, `GET /projects/{id}/transcript`,
      `PATCH /transcript/segments/{id}`.
- [x] Тесты: 121 в наборе, включая распознавание реальной английской и русской речи.

**Демо:** `scripts/smoke_stt.py` загружает запись, ставит задание, worker распознаёт её
локальной моделью. Проверено на двух языках:

| Фикстура | Результат |
|---|---|
| `speech_en.wav` (9.4 с) | «Hello world! This is a test of the speech recognition pipeline. Motion clips AI turns long videos into short clips.» — 2 сегмента, 20 слов |
| `speech_ru.wav` (10.1 с) | «Привет! Это проверка распознавания речи. Мы превращаем длинные видео в короткие ролики с субтитрами.» — 3 сегмента, 14 слов |

Скорость на CPU с моделью `tiny`: ~0,5 с на 10 с аудио после загрузки модели.

**Осознанные ограничения этапа:**
- [ ] Diarization не реализована: `speaker_id` в схеме есть, но провайдер его не заполняет.
- [ ] Нет выбора модели по качеству/языку в UI — только конфигурация (`STT_MODEL_SIZE`).
- [ ] Извлечённое аудио не кэшируется в хранилище: пересоздаётся при повторной транскрипции.
- [ ] Внешние STT-провайдеры (Whisper API, Deepgram и т.п.) не подключены — интерфейс готов,
      включаются вместе с ключами и `PROVIDER_LIVE_MODE`.

## Stage 5 — Поиск клипов (Clip Analysis) (Phase 1)

- [ ] Промпт + JSON Schema для кандидатов (§5.5), валидация выхода LLM, версионирование промпта/модели.
- [ ] LLM adapter: `mock` + реальный провайдер, конфигурируемый.
- [ ] Поиск по типам (story/tip/opinion/fact/list/comparison/qa), пользовательские инструкции.
- [ ] Оценка `editorial_score` + `score_explanation` + `warnings` (не прогноз охватов).
- [ ] CRUD кандидатов, границы по словам, защита от дублей и выдуманных реплик.

## Stage 6 — Frontend: каркас, auth, Dashboard, Projects (Phase 1)

- [ ] Next.js + TypeScript + Tailwind + shadcn/ui, i18n EN/RU.
- [ ] Sign Up / Login, Dashboard с фильтрами (All/Repurpose/Product Ads/Processing/Completed/Failed).
- [ ] New Project (выбор workflow), Project page, Brand Kit, Media Library (базово).

## Stage 7 — Candidate Clips UI и базовый редактор (Phase 1)

- [ ] Карточки кандидатов: превью, таймкоды, transcript, тип, score, explanation, warnings.
- [ ] Правка границ, preview участка, редактирование субтитров, вкл/выкл графики.
- [ ] Пакетный выбор → запуск рендера, показ прогноза кредитов до запуска.

## Stage 8 — Auto Reframe и preview (Phase 1)

- [ ] Center Crop, Single Speaker Face Follow, Manual Reframe; Two-Person Split (ограниченно).
- [ ] Детекция/трекинг лица (OpenCV/MediaPipe), сглаживание окна, отсутствие скачков.
- [ ] Превью-рендер в низком разрешении, вертикальный MP4 1080×1920.

## Stage 9 — Motion Design Engine (Phase 1)

- [ ] Composition JSON (§7.5) + валидация схемой.
- [ ] 4 пресета: Bold Creator, Premium Editorial, Business Explainer, Product Motion.
- [ ] Компоненты: Animated Captions, Active Word Highlight, Keyword Pop-up, Title Card,
      Quote Card, Number Highlight, List, Comparison, CTA, Logo.
- [ ] Word-level ASS-субтитры, кириллица, safe areas + overlay превью.

## Stage 10 — Render queue и Export Center (Phase 1)

- [ ] `RenderJob`, параллельный рендер с ограничением, прогресс, отмена.
- [ ] Экспорт 1080×1920 MP4 H.264/AAC, метаданные экспорта (§9.3).
- [ ] Export Center: скачивание, ZIP-архив, повторный рендер, чек-лист публикации.

## Stage 11 — Product Ad Studio: товар и Product Truth Guard (Phase 2)

- [ ] `Product`, `ProductAttribute`, `ProductClaim` + извлечение фактов (LLM adapter).
- [ ] Product Truth Guard: статусы confirmed/user_confirmed/unsupported/rejected, привязка к источнику.
- [ ] Неподтверждённые claims не попадают в сценарий автоматически.
- [ ] Загрузка товарных фото/видео, права и согласия (`RightsConsent`).

## Stage 12 — Ad Brief, концепции, storyboard (Phase 2)

- [ ] Ad Brief (цель, аудитория, рынок, язык, тон, длительность, CTA, платформа, стиль).
- [ ] 3–5 концепций + 3–5 hook-вариантов, структура Hook→Problem→Product→Benefits→Proof→CTA.
- [ ] Storyboard/сцены, редактирование порядка/длительности/текста/материалов.
- [ ] Запрет фиктивных отзывов от первого лица.

## Stage 13 — Рекламные композиции и TTS (Phase 2)

- [ ] Product Showcase, Feature Highlights, Motion Ad (MVP-типы); Creator Footage — при правах.
- [ ] Оригинальное фото товара как защищённый foreground layer, без деформации.
- [ ] TTS adapter (mock + реальный), озвучка, смена голоса.
- [ ] Экспорт вертикального MP4, disclosure-напоминания.

## Stage 14 — Usage Ledger, кредиты, биллинг (Phase 2–3)

- [ ] `UsageLedger`: оценка → показ стоимости → резерв → списание факта → возврат при сбое.
- [ ] Запрет unlimited-планов, лимиты длительности/рендеров, preview в низком разрешении.
- [ ] Отключение дорогого провайдера администратором, себестоимость по проекту/клипу.

## Stage 15 — Аналитика, наблюдаемость, приёмка (Phase 3+)

- [ ] События продукта и метрики (§21), стоимость на минуту/клип/креатив.
- [ ] Rate limiting, audit log, политика хранения и удаления.
- [ ] E2E QA по критериям приёмки §20 + тест-матрица §20.4.
- [ ] Чек-лист AI/commercial disclosure (`PolicySnapshot`).

---

## Правила работы на каждом этапе (ТЗ §24)

1. Сначала описать план изменений.
2. Не переписывать существующие модули без причины.
3. Создавать миграции БД.
4. Покрывать критичные функции тестами.
5. Фиксировать API contracts.
6. Добавлять обработку ошибок.
7. Не хранить ключи в исходном коде.
8. Не вызывать платные внешние API без test mode/лимита.
9. Обновлять README и `.env.example`.
10. Не объявлять задачу завершённой до успешного end-to-end теста.
