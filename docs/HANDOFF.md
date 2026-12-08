# Как продолжить работу (handoff)

Состояние на 9 декабря 2026: 232 теста зелёные, `ruff` чисто, `pnpm build` зелёный,
рабочая копия без незакоммиченных изменений. Соответствие ТЗ §20 — `docs/ACCEPTANCE.md`.

## Проверка за минуту

```powershell
.\scripts\dev.cmd lint      # ruff check + format --check
.\scripts\dev.cmd test      # 232 теста
.\scripts\dev.cmd web-build # frontend
```

Полный запуск: `dev.cmd migrate`, затем в трёх терминалах `dev.cmd run`, `dev.cmd worker`,
`dev.cmd web`. Сквозные проверки: `smoke`, `smoke-media`, `smoke-worker`, `smoke-stt`, `smoke-clips`.

## Что делать первым

1. **Подключить реальную LLM.** Адаптер `app/adapters/llm/openai_compatible.py` готов,
   включается `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`, `LLM_API_KEY`,
   `PROVIDER_LIVE_MODE=true`. Для локального варианта — Ollama по адресу
   `http://localhost:11434/v1`. После подключения прогнать `scripts/smoke_clips.py`
   и сравнить отбор с текущим mock на одних и тех же файлах.
2. **Прогнать матрицу §20.4** на реальных файлах (шум, два спикера, быстрая речь,
   товары со сложной формой). Фикстур для этого в репозитории нет — нужны пользовательские.
3. **Довести рекламные композиции**: три типа (Showcase / Feature Highlights / Motion Ad)
   сейчас различаются только текстом концепции, а не визуальной композицией.

## Где что лежит

| Задача | Файл |
|---|---|
| Поиск клипов, промпт и валидация | `app/services/clip_analysis.py`, `app/services/prompts/clip_analysis.py` |
| Кадрирование | `app/services/reframe.py` |
| Субтитры, пресеты, композиция | `app/services/motion/` |
| Превью и финальный рендер | `app/services/preview_render.py`, `app/services/exports.py` |
| Реклама: факты, брифы, рендер | `app/services/products.py`, `app/services/ads.py`, `app/services/ad_render.py` |
| Кредиты | `app/services/usage.py` |
| Очередь и worker | `app/adapters/queue/`, `app/worker/` |
| Экраны | `frontend/src/app/` |

## Правила, которые стоит сохранить

- Никаких секретов в коде; реальные вызовы только при `PROVIDER_LIVE_MODE=true`.
- Неподтверждённые факты не попадают в рекламный сценарий — это проверяется тестами
  в `tests/test_products.py` и `tests/test_ads.py`.
- Правки Python-файлов делать редактором, а не подстановками в PowerShell: за сессию
  трижды ломались файлы из-за частичного применения замен.
- Каждый этап заканчивается зелёными тестами и обновлённым `docs/ROADMAP.md`.
