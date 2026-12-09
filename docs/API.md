# API-контракт (реализовано на Stage 1)

Базовый префикс: `/api/v1`. Все ответы — JSON. Аутентификация — заголовок
`Authorization: Bearer <access_token>`. Интерактивная документация — `/docs`.

Полный перечень эндпоинтов из ТЗ §12 добавляется по этапам; здесь только то, что реально
работает и покрыто тестами.

## Формат ошибок

Любая ошибка имеет единую форму. Сообщение безопасно для показа пользователю (ТЗ §10.3).

```json
{
  "error": {
    "code": "validation_error",
    "message": "Some fields are invalid. Check the highlighted values and try again.",
    "details": {"fields": [{"loc": "password", "message": "String should have at least 8 characters", "type": "string_too_short"}]}
  }
}
```

| `code` | HTTP | Когда |
|---|---|---|
| `validation_error` | 422 | Невалидное тело/параметры запроса |
| `unauthorized` | 401 | Нет токена, токен истёк/подделан, неверный пароль |
| `forbidden` | 403 | Аккаунт закрыт или недостаточно прав в пространстве |
| `not_found` | 404 | Ресурса нет **или** он чужой (существование не подтверждаем) |
| `conflict` / `email_taken` | 409 | Дубликат (например, email уже зарегистрирован) |
| `internal_error` | 500 | Непредвиденная ошибка; подробности только в журнале |

## Служебное

### `GET /health`

```json
{"status": "ok", "database": "ok", "env": "dev", "version": "0.1.0"}
```

Дополнительно `GET /health` без префикса — короткая проверка для балансировщика.

## Аутентификация

### `POST /auth/register` → `201`

```json
{"email": "user@example.com", "password": "Sup3rSecret!", "display_name": "Creator", "locale": "en"}
```

Ответ: `user`, `tokens` (`access_token`, `refresh_token`, `token_type`, `expires_in`),
`email_confirmation_token` (не `null` только если включено подтверждение email).

Побочные эффекты: создаётся личное рабочее пространство и основной Brand Kit.

### `POST /auth/login` → `200`

```json
{"email": "user@example.com", "password": "Sup3rSecret!"}
```

Ответ — `TokenPair`. `401 unauthorized` при неверной паре; `403` если аккаунт закрыт
или не подтверждён email.

### `POST /auth/refresh` → `200`

```json
{"refresh_token": "..."}
```

Access-токен в качестве refresh отклоняется (`401`).

### `GET /auth/me` → `200`

```json
{"user": {"id": "...", "email": "...", "locale": "en", "account_status": "active", "..." : "..."}, "workspace_ids": ["..."]}
```

### `POST /auth/confirm-email` → `200`

```json
{"token": "<email_confirmation_token>"}
```

### `POST /auth/logout` → `204`

Клиент удаляет токены. Отзыв по списку появится вместе с командной версией.

### `DELETE /auth/me` → `204`

Закрывает аккаунт: `account_status = closed`, дальнейшие запросы с его токенами → `401`.

## Рабочие пространства

| Метод | Путь | Описание |
|---|---|---|
| `POST` | `/workspaces` | Создать пространство (создатель становится владельцем) |
| `GET` | `/workspaces` | Список пространств пользователя |
| `GET` | `/workspaces/{id}` | Одно пространство |
| `PATCH` | `/workspaces/{id}` | Переименовать (только владелец → иначе `403`) |
| `DELETE` | `/workspaces/{id}` | Удалить вместе с проектами и Brand Kit |

## Проекты

| Метод | Путь | Описание |
|---|---|---|
| `POST` | `/projects` | Создать проект |
| `GET` | `/projects?workspace_id=…` | Список; фильтры `workflow_type`, `status`, `include_archived` |
| `GET` | `/projects/{id}` | Один проект |
| `PATCH` | `/projects/{id}` | Изменить `title`, `description`, `brand_kit_id`, `status`, `settings` |
| `POST` | `/projects/{id}/archive` | Архивировать |
| `DELETE` | `/projects/{id}` | Удалить |

Создание:

```json
{
  "workspace_id": "uuid",
  "workflow_type": "repurpose",
  "title": "Podcast clipping",
  "brand_kit_id": "uuid|null",
  "settings": {"language": "ru", "clip_length": "30-45", "style": "bold_creator"}
}
```

Правила: `workflow_type` = `repurpose` (Product Ad Studio удалён); `brand_kit_id` обязан принадлежать
тому же пространству (иначе `404`); новый проект получает `status = draft`; архивированные
проекты не попадают в список без `include_archived=true`.

## Brand Kit

| Метод | Путь | Описание |
|---|---|---|
| `POST` | `/brand-kits` | Создать (`workspace_id` в теле) |
| `GET` | `/brand-kits?workspace_id=…` | Список |
| `GET` | `/brand-kits/{id}` | Один набор |
| `PATCH` | `/brand-kits/{id}` | Изменить |

```json
{
  "workspace_id": "uuid",
  "name": "Client B",
  "colors": {"primary": "#111827", "secondary": "#F9FAFB", "accent": "#F97316"},
  "font_config": {"family": "Inter", "weight": 700},
  "caption_config": {"style": "bold_creator", "highlight_color": "#F97316"},
  "motion_preset": "bold_creator",
  "logo_position": "bottom_right",
  "cta_style": "pill",
  "glossary": ["MotionClips AI"],
  "is_default": true
}
```

Инвариант: у пространства ровно один `is_default = true`. Первый набор становится основным
автоматически; установка нового основного снимает флаг с прежнего.

## Media Library и загрузка

Загрузка в три шага: `initiate` → передача частей → `complete`. Файл получает статус `ready`
только после проверки типа, размера, читаемости, наличия аудиодорожки и лимита длительности.

### `POST /assets/upload/initiate` → `201`

```json
{
  "workspace_id": "uuid",
  "project_id": "uuid|null",
  "asset_type": "source_video",
  "filename": "podcast.mp4",
  "mime_type": "video/mp4",
  "size_bytes": 104857600
}
```

Ответ:

```json
{
  "asset_id": "uuid",
  "upload_id": "uuid",
  "upload_mode": "multipart",
  "part_size_bytes": 8388608,
  "total_parts": 13,
  "parts": [{"part_number": 1, "method": "PUT", "url": "/api/v1/assets/upload/<id>/parts/1"}],
  "presigned_put_url": null,
  "expires_at": "2026-12-08T23:10:00Z"
}
```

`asset_type` ∈ `source_video | audio | image | logo | font | output`.
Допустимые MIME проверяются по типу ресурса; `text/*` и прочее отклоняются с
`400 unsupported_mime_type`.

Если `parts[].url` начинается с `/` — это путь относительно API-базиса клиента
(локальный драйвер). Если это полный `http(s)`-адрес — прямая загрузка в объектное
хранилище по подписанной ссылке (`upload_mode = "direct"`).

### `PUT /assets/upload/{upload_id}/parts/{part_number}` → `200`

Тело — сырые байты части. Возвращает `{"part_number": 1, "size_bytes": 8388608, "etag": "sha256…"}`.
Повторная передача той же части идемпотентна по номеру.

Отказы: `400 part_out_of_range`, `400 upload_expired`, `400 upload_not_open`,
`413 part_too_large`.

### `POST /assets/upload/complete` → `200`

```json
{"upload_id": "uuid"}
```

Возвращает `AssetOut`. Повторный вызов для уже готового ресурса идемпотентен.

| `code` | HTTP | Причина |
|---|---|---|
| `upload_incomplete` | 400 | Не все части получены |
| `size_mismatch` | 400 | Фактический размер не совпал с объявленным |
| `upload_expired` | 400 | Истёк срок сессии загрузки |
| `no_audio_stream` | 422 | В файле нет аудиодорожки (ТЗ §5.1) |
| `not_a_video` | 422 | Нет видеодорожки |
| `duration_exceeded` | 422 | Дольше `UPLOAD_MAX_DURATION_MINUTES` |
| `probe_failed` | 422 | Файл не читается как медиа |

### `POST /assets/upload/{upload_id}/cancel` → `204`

Отменяет сессию и удаляет принятые части.

### `GET /assets?workspace_id=…` → `200`

Фильтры: `project_id`, `asset_type`, `status`. Возвращает `AssetOut[]`.

### `GET /assets/{asset_id}` → `200`, `DELETE /assets/{asset_id}` → `204`

Удаление убирает объект из хранилища и строку ресурса.

`AssetOut` содержит метаданные из FFprobe: `duration_ms`, `width`, `height`, `fps`,
`video_codec`, `audio_codec`, `audio_streams`, а также `warnings` (например,
`low_resolution`) и, для отклонённых файлов, `failure_code` / `failure_message`.

## Фоновые задания

Любая длительная операция выполняется асинхронно (ТЗ §17.2): эндпоинт создаёт задание и
возвращает `202`, состояние читается отдельно.

### `GET /jobs?workspace_id=…` → `200`

Фильтры: `project_id`, `task_type`, `status`, `limit` (1–200, по умолчанию 50).

### `GET /jobs/{job_id}` → `200`

```json
{
  "id": "uuid",
  "task_type": "media.probe_asset",
  "status": "queued",
  "progress": 0,
  "progress_message": null,
  "attempts": 0,
  "max_attempts": 3,
  "result": {},
  "error_code": null,
  "user_safe_error_message": null,
  "cancellation_requested": false,
  "created_at": "...",
  "started_at": null,
  "completed_at": null
}
```

`status` ∈ `queued | running | succeeded | failed | cancelled`.

### `POST /jobs/{job_id}/cancel` → `200`

Задание в статусе `queued` отменяется сразу; у `running` выставляется флаг, и worker
останавливается при следующем отчёте о прогрессе. Завершённое задание отменить нельзя —
`409 job_not_cancellable`.

### `GET /jobs/{job_id}/events` → `text/event-stream`

Поток Server-Sent Events с компактными снимками прогресса. Событие `end` закрывает поток;
поток живёт не более 5 минут.

```
data: {"job_id": "…", "status": "running", "progress": 40, "message": "Reading media metadata", …}

event: end
data: {}
```

### `POST /assets/{asset_id}/reprobe` → `202`

Ставит задание `media.probe_asset`: перечитать метаданные файла и переоценить пригодность.
Полезно после прямой загрузки в объектное хранилище. Возвращает `JobOut`.

Повторяемые ошибки (сбои провайдера, внутренние) ставятся на повтор с растущей паузой;
неповторяемые (нет аудиодорожки, неизвестный тип задания) завершают задание сразу.

## Транскрипция

### `POST /projects/{project_id}/repurpose/analyze` → `202`

Запускает обработку исходного видео. На текущем этапе — транскрипцию; поиск клипов
добавляется следующим этапом в это же задание.

```json
{"asset_id": "uuid|null", "language": "ru|null"}
```

`asset_id` необязателен: без него берётся самый свежий готовый `source_video` проекта.
`language` должен быть включён в `STT_SUPPORTED_LANGUAGES`, иначе `400 unsupported_language`.

Ответ — `JobOut`. Ошибки: `400 no_source_asset` (видео ещё не загружено),
`409 wrong_workflow` (проект не Repurpose), `409 asset_not_ready`.

### `GET /projects/{project_id}/transcript` → `200`

Возвращает последнюю версию транскрипции:

```json
{
  "id": "uuid",
  "language": "ru",
  "provider": "faster_whisper",
  "model_name": "faster-whisper/tiny",
  "duration_ms": 10092,
  "status": "ready",
  "version": 1,
  "word_count": 14,
  "segments": [
    {
      "id": "uuid",
      "segment_index": 0,
      "speaker_id": null,
      "start_ms": 0,
      "end_ms": 1200,
      "text": "Привет!",
      "original_text": "Привет!",
      "is_edited": false,
      "confidence": -0.31,
      "words": [
        {"id": "uuid", "word_index": 0, "start_ms": 0, "end_ms": 560, "word": "Привет", "confidence": 0.91}
      ]
    }
  ]
}
```

Если транскрипции ещё нет — `404 not_found`.

### `PATCH /transcript/segments/{segment_id}` → `200`

```json
{"text": "Исправленный текст"}
```

Меняет `text`, сохраняя машинный `original_text` (требование ТЗ §5.2). Повторная правка
не перезаписывает исходный текст. Пустой текст отклоняется: `400 empty_text`.

## Кандидаты клипов

### `GET /projects/{project_id}/clip-candidates` → `200`

Фильтр `status` (`proposed | accepted | rejected`). Сортировка: по `editorial_score` убыв.

```json
[
  {
    "id": "uuid",
    "project_id": "uuid",
    "start_ms": 0,
    "end_ms": 8540,
    "duration_ms": 8540,
    "title": "Hello world test speech recognition pipeline",
    "hook": "Hello world!",
    "clip_type": "story",
    "editorial_score": 91,
    "explanation": "Opens with a complete thought, stays self-contained, fits the 4-12s target (8s).",
    "transcript_snapshot": "Hello world! This is a test ...",
    "warnings": [],
    "status": "proposed",
    "is_manual": false,
    "prompt_version": "clip-analysis-v2",
    "llm_provider": "mock",
    "llm_model": "mock-clip-analyzer-v1"
  }
]
```

`editorial_score` — внутренняя редакторская оценка 0–100, **не** прогноз просмотров (ТЗ §5.4).

### `POST /projects/{project_id}/clip-candidates` → `201`

Ручной кандидат (пользователь сам выделил фрагмент):

```json
{"start_ms": 1000, "end_ms": 4000, "title": "Manual cut", "hook": "", "clip_type": "story"}
```

Создаётся сразу в статусе `accepted` с `is_manual = true`. `end_ms <= start_ms` → `400 invalid_bounds`.

### `PATCH /clip-candidates/{clip_id}` → `200`

Любое из полей: `start_ms`, `end_ms`, `title`, `hook`, `description`, `clip_type`,
`explanation`, `edited_transcript`, `status`, `motion_preset`, `captions`, `look`.
Невалидные границы → `400 invalid_bounds`, неизвестный статус → `400 invalid_status`.

`look` — частичный вид субтитров, сливается с сохранённым в `edit.look`: `style`
(`pop|karaoke|fade`), `highlight` (`box|color|none`), `text_color`, `accent_color` (`#RRGGBB`),
`font` (`black|impact|clean|serif|mono`), `size` (`s|m|l`), `uppercase`, `position`
(`auto|top|middle|bottom`), `callouts`, `hook`. Пустая строка сбрасывает поле к пресету,
недопустимые значения игнорируются. Превью и экспорт читают сохранённый вид.

### `PATCH /projects/{project_id}/clip-candidates/look` → `200`

Один стиль для нескольких клипов. Тело: `clip_ids` (пустой список — все принятые клипы
проекта), `look`, `reset` (сначала вернуть вид к значениям по умолчанию), `motion_preset`,
`captions`. Ответ — список изменённых клипов. Неизвестный или чужой id → `404`, при этом
ничего не меняется.

### `DELETE /clip-candidates/{clip_id}` → `204`

### `POST /projects/{project_id}/clips/analyze` → `202`

Повторный поиск клипов по уже готовому транскрипту (без новой транскрипции):

```json
{"instructions": "Only practical tips", "max_candidates": 3}
```

Прежние предложения AI заменяются, ручные кандидаты сохраняются. Без транскрипта →
`400 no_transcript`.

### Правила, которые сервис применяет к ответу модели (ТЗ §5.5)

| Правило | Поведение |
|---|---|
| Границы не на границе слова | притягиваются к ближайшей границе (±1,5 с) |
| Длительность вне диапазона пресета | кандидат отбрасывается (`duration_out_of_range`) |
| Текст не совпадает с транскриптом | берётся текст транскрипта + warning `transcript_corrected` |
| Текст не пересекается с транскриптом | кандидат отбрасывается (`invented_transcript`) |
| Пересечение с другим кандидатом > 50 % | отбрасывается (`duplicate_overlap`) |
| `editorial_score` вне 0–100 | ответ модели отклоняется целиком (`422` от провайдера/схемы) |

### `POST /assets/{asset_id}/access-url` → `200`

Короткоживущая ссылка на содержимое файла (ТЗ §15.5). Нужна потому, что браузер не может
отправить заголовок `Authorization` в `<video src>`:

```json
{
  "url": "/api/v1/assets/<asset_id>/content?token=<signed>",
  "expires_at": "2026-12-08T19:40:34+00:00"
}
```

Токен подписан, привязан к конкретному файлу и рабочему пространству, живёт
`ASSET_ACCESS_TTL_SECONDS` (по умолчанию 15 минут).

### `GET /assets/{asset_id}/content?token=…` → `200 | 206 | 416`

Содержимое файла. Поддерживает `Range` — без этого плеер не даёт перематывать видео:

| Запрос | Ответ |
|---|---|
| без `Range` | `200`, полный файл, `Accept-Ranges: bytes` |
| `Range: bytes=0-1023` | `206`, `Content-Range: bytes 0-1023/<size>` |
| `Range: bytes=10200-` | `206`, от указанного байта до конца |
| `Range: bytes=-16` | `206`, последние 16 байт |
| диапазон вне файла | `416`, `Content-Range: bytes */<size>` |
| чужой/истёкший токен | `401` или `403` |

## Auto Reframe и превью клипа

### `POST /clip-candidates/{clip_id}/preview` → `202`

Ставит рендер вертикального превью. Тело необязательно:

```json
{"crop_mode": "center", "crop_offset": 0.5}
```

`crop_mode` ∈ `center | manual | face_follow`. `crop_offset` (0…1) задаёт горизонтальное
положение окна для `manual`. Возвращает `JobOut` с `task_type = "clip.preview_render"`.

Результат задания:

```json
{
  "clip_id": "uuid",
  "width": 540,
  "height": 960,
  "duration_ms": 2000,
  "mode": "face_follow",
  "face_hits": 0,
  "face_samples": 0,
  "warnings": ["no_face_detected"]
}
```

`ClipOut` после рендера содержит `preview_status` (`none | rendering | ready | failed`),
`preview_width`/`preview_height`, `preview_error` и `reframe` с параметрами окна
(`mode`, `source`, `crop`, `keyframes`, `face_hits`, `warnings`).

### `POST /clip-candidates/{clip_id}/preview-url` → `200`

```json
{"url": "/api/v1/clip-candidates/<id>/preview?token=<signed>", "expires_at": "…"}
```

Пока превью не готово — `409 preview_not_ready`.

### `GET /clip-candidates/{clip_id}/preview?token=…` → `200 | 206 | 416`

Поток MP4 с поддержкой `Range` (те же правила, что и для исходника).

## Изоляция арендаторов

Все ресурсы проверяются на членство в рабочем пространстве. Чужой проект, Brand Kit или
пространство возвращают `404 not_found`, а не `403` — сервис не подтверждает существование
чужих объектов.
## Motion Design

### `GET /motion/presets` → `200`

Визуальные пресеты как данные: `id`, `name`, `font`, `font_size`, `bold`, `uppercase`,
`primary`, `accent`, `outline`, `animation`. Клиент не хардкодит палитру.

### Параметры превью с графикой

`POST /clip-candidates/{clip_id}/preview` дополнительно принимает:

```json
{"motion_preset": "bold_creator", "captions": true}
```

`motion_preset` сохраняется в клипе; если не задан — берётся из Brand Kit проекта.
`ClipOut` отдаёт `motion_preset`, `captions_enabled` и `composition` (структура §7.5:
canvas, background, layers с таймингами и анимациями, template_id/version).

### Параметры монтажа

`POST /clip-candidates/{clip_id}/preview` принимает и настройки монтажа:

```json
{"pace": "natural", "remove_fillers": true, "zooms": true}
```

`pace` ∈ `off | natural | tight`: не вырезать паузы, вырезать с живым темпом или плотно.
`remove_fillers` вырезает звуки-заминки («э-э», «мм», «uh», «um»), `zooms` включает панч-зумы
на склейках и наезд на длинных кусках. Настройки сохраняются в клипе и применяются
и к превью, и к экспорту.

`ClipOut.edit`:

```json
{
  "settings": {"pace": "natural", "remove_fillers": true, "zooms": true},
  "last": {"source_ms": 43640, "duration_ms": 35612, "removed_ms": 8028, "cuts": 10,
           "fillers_removed": 0, "graphics": "remotion", "callouts": 1, "version": "edit-v1"},
  "moments": 1
}
```

`duration_ms` экспорта — длительность уже смонтированного клипа; `render_settings.edit`
экспорта хранит тот же итог монтажа.

Результат задания содержит `motion_preset`, `captions`, `caption_lines`, а `reframe.warnings`
может включать `outside_safe_area`, если текстовый блок попал в интерфейсную зону.
## Рендер и экспорт

### `POST /clip-candidates/{clip_id}/render` → `202`

Ставит задание `clip.render_export`: финальный вертикальный MP4 1080×1920 с субтитрами.
Результат задания: `export_id`, `width`, `height`, `duration_ms`, `file_size`,
`motion_preset`, `captions`, `caption_lines`, `safe_area_ok`.

### `POST /projects/{project_id}/render` → `202`

```json
{"clip_ids": ["uuid", "uuid"]}
```

Без тела рендерит все клипы со статусом `accepted`. Если рендерить нечего —
`400 no_clips_to_render`. Возвращает список `JobOut`.

### `GET /projects/{project_id}/exports` → `200`

Список `ExportAsset`: размер файла, длительность, разрешение, кодек, шаблон и версия,
`render_settings`, дата создания.

### `POST /exports/{export_id}/download-url` → `200`

```json
{"url": "/api/v1/exports/<id>/content?token=<signed>", "expires_at": "…"}
```

### `GET /exports/{export_id}/content?token=…` → `200 | 206 | 416`

Поток MP4 с `Content-Disposition: attachment` и поддержкой `Range`.

### `DELETE /exports/{export_id}` → `204`

Удаляет файл из хранилища и запись.
