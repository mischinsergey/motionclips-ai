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

Правила: `workflow_type` ∈ `repurpose | product_ads`; `brand_kit_id` обязан принадлежать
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

## Изоляция арендаторов

Все ресурсы проверяются на членство в рабочем пространстве. Чужой проект, Brand Kit или
пространство возвращают `404 not_found`, а не `403` — сервис не подтверждает существование
чужих объектов.
