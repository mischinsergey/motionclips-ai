"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { readLocale, writeLocale } from "./storage";

export type Locale = "en" | "ru";

type Dictionary = Record<string, string>;

const en: Dictionary = {
  "app.name": "MotionClips AI",
  "app.tagline": "One place for short clips and product ads",
  "common.signIn": "Sign in",
  "common.signUp": "Create account",
  "common.signOut": "Sign out",
  "common.email": "Email",
  "common.password": "Password",
  "common.name": "Name",
  "common.create": "Create",
  "common.cancel": "Cancel",
  "common.save": "Save",
  "common.delete": "Delete",
  "common.loading": "Loading…",
  "common.retry": "Try again",
  "common.language": "Language",
  "common.back": "Back",
  "common.optional": "optional",
  "common.minutes": "min",
  "common.seconds": "s",
  "auth.loginTitle": "Welcome back",
  "auth.loginSubtitle": "Sign in to continue working on your projects.",
  "auth.registerTitle": "Create your workspace",
  "auth.registerSubtitle": "Upload a long video and get a set of ready short clips.",
  "auth.noAccount": "No account yet?",
  "auth.haveAccount": "Already registered?",
  "auth.passwordHint": "At least 8 characters",
  "auth.submitLogin": "Sign in",
  "auth.submitRegister": "Create account",
  "nav.home": "Home",
  "nav.projects": "Projects",
  "nav.brandKit": "Brand Kit",
  "nav.media": "Media Library",
  "nav.billing": "Billing",
  "dashboard.title": "Projects",
  "dashboard.subtitle": "Everything you have produced in this workspace.",
  "dashboard.newProject": "New project",
  "dashboard.empty.title": "No projects yet",
  "dashboard.empty.body": "Create your first project, upload a video and let the editor find the moments.",
  "filter.all": "All",
  "filter.repurpose": "Repurpose",
  "filter.productAds": "Product Ads",
  "filter.processing": "Processing",
  "filter.completed": "Completed",
  "filter.failed": "Failed",
  "workflow.new.title": "What are we making?",
  "workflow.new.subtitle": "Choose the workflow, name the project and start.",
  "workflow.repurpose.name": "Repurpose Studio",
  "workflow.repurpose.desc": "Long video → short vertical clips with captions and graphics.",
  "workflow.productAds.name": "Product Ad Studio",
  "workflow.productAds.desc": "Product and its real media → several ad creatives.",
  "workflow.projectName": "Project name",
  "workflow.create": "Create project",
  "project.upload.title": "Source video",
  "project.upload.hint": "MP4, MOV or WebM up to 1 GB and 60 minutes.",
  "project.upload.choose": "Choose file",
  "project.upload.uploading": "Uploading",
  "project.upload.ready": "File ready",
  "project.upload.meta": "duration",
  "project.analyze": "Find clips",
  "project.analyze.hint": "Transcription and clip discovery run in the background.",
  "project.analyzing": "Working on it…",
  "project.transcript.title": "Transcript",
  "project.transcript.empty": "The transcript appears after the analysis.",
  "project.transcript.language": "Language",
  "project.transcript.provider": "Model",
  "project.transcript.words": "words",
  "project.candidates.title": "Clip candidates",
  "project.candidates.empty": "No candidates yet. Run the analysis.",
  "project.candidates.reanalyze": "Find more clips",
  "project.candidates.instructions": "Instructions for the editor (optional)",
  "project.candidates.instructionsPlaceholder": "For example: only practical advice, no ads",
  "project.candidates.accept": "Accept",
  "project.candidates.reject": "Reject",
  "project.candidates.restore": "Back to proposed",
  "project.candidates.score": "Editorial score",
  "project.candidates.scoreNote": "Internal craft estimate, not a view forecast",
  "project.candidates.manual": "Manual",
  "project.candidates.warnings": "Warnings",
  "project.candidates.explanation": "Why this moment",
  "project.segment.edit": "Fix text",
  "project.segment.save": "Save",
  "project.segment.original": "Original",
  "project.segment.edited": "Edited",
  "job.queued": "Queued",
  "job.running": "Running",
  "job.succeeded": "Done",
  "job.failed": "Failed",
  "job.cancelled": "Cancelled",
  "job.stage": "Stage",
  "error.generic": "Something went wrong. Please try again.",
  "error.unauthorized": "Please sign in again.",
  "project.player.empty": "The preview appears after the file is uploaded.",
  "project.player.jump": "Jump to start",
  "project.player.playFragment": "Play fragment",
  "project.player.pause": "Pause",
  "project.bounds.title": "Clip bounds",
  "project.bounds.start": "Start, s",
  "project.bounds.end": "End, s",
  "project.bounds.save": "Save bounds",
  "project.bounds.invalid": "End must be after start",
  "project.batch.selected": "selected",
  "project.batch.acceptSelected": "Accept selected",
  "project.batch.rejectSelected": "Reject selected",
  "project.batch.clear": "Clear selection",
  "brandKit.title": "Brand Kit",
  "brandKit.subtitle": "Colours, typography and motion preset used in every clip.",
  "brandKit.name": "Brand name",
  "brandKit.primary": "Primary colour",
  "brandKit.secondary": "Secondary colour",
  "brandKit.accent": "Accent colour",
  "brandKit.font": "Font family",
  "brandKit.motionPreset": "Motion preset",
  "brandKit.logoPosition": "Logo position",
  "brandKit.glossary": "Brand glossary",
  "brandKit.glossaryHint": "One term per line, used to keep brand spelling consistent.",
  "brandKit.saved": "Saved",
  "media.title": "Media Library",
  "media.subtitle": "Everything uploaded to this workspace.",
  "media.empty": "No files yet.",
  "media.delete": "Delete",
  "media.project": "Project",
  "media.unattached": "Not linked",
  "media.status": "Status",
};

const ru: Dictionary = {
  "app.name": "MotionClips AI",
  "app.tagline": "Одно место для коротких роликов и рекламы товаров",
  "common.signIn": "Вход",
  "common.signUp": "Регистрация",
  "common.signOut": "Выйти",
  "common.email": "Email",
  "common.password": "Пароль",
  "common.name": "Имя",
  "common.create": "Создать",
  "common.cancel": "Отмена",
  "common.save": "Сохранить",
  "common.delete": "Удалить",
  "common.loading": "Загрузка…",
  "common.retry": "Повторить",
  "common.language": "Язык",
  "common.back": "Назад",
  "common.optional": "необязательно",
  "common.minutes": "мин",
  "common.seconds": "с",
  "auth.loginTitle": "С возвращением",
  "auth.loginSubtitle": "Войдите, чтобы продолжить работу над проектами.",
  "auth.registerTitle": "Создайте рабочее пространство",
  "auth.registerSubtitle": "Загрузите длинное видео и получите набор готовых коротких роликов.",
  "auth.noAccount": "Ещё нет аккаунта?",
  "auth.haveAccount": "Уже зарегистрированы?",
  "auth.passwordHint": "Не меньше 8 символов",
  "auth.submitLogin": "Войти",
  "auth.submitRegister": "Создать аккаунт",
  "nav.home": "Главная",
  "nav.projects": "Проекты",
  "nav.brandKit": "Brand Kit",
  "nav.media": "Медиатека",
  "nav.billing": "Биллинг",
  "dashboard.title": "Проекты",
  "dashboard.subtitle": "Всё, что создано в этом рабочем пространстве.",
  "dashboard.newProject": "Новый проект",
  "dashboard.empty.title": "Пока нет проектов",
  "dashboard.empty.body": "Создайте первый проект, загрузите видео и позвольте редактору найти моменты.",
  "filter.all": "Все",
  "filter.repurpose": "Repurpose",
  "filter.productAds": "Product Ads",
  "filter.processing": "В работе",
  "filter.completed": "Готовые",
  "filter.failed": "С ошибкой",
  "workflow.new.title": "Что создаём?",
  "workflow.new.subtitle": "Выберите сценарий, назовите проект и начните.",
  "workflow.repurpose.name": "Repurpose Studio",
  "workflow.repurpose.desc": "Длинное видео → короткие вертикальные ролики с субтитрами и графикой.",
  "workflow.productAds.name": "Product Ad Studio",
  "workflow.productAds.desc": "Товар и его реальные материалы → несколько рекламных креативов.",
  "workflow.projectName": "Название проекта",
  "workflow.create": "Создать проект",
  "project.upload.title": "Исходное видео",
  "project.upload.hint": "MP4, MOV или WebM до 1 ГБ и 60 минут.",
  "project.upload.choose": "Выбрать файл",
  "project.upload.uploading": "Загрузка",
  "project.upload.ready": "Файл готов",
  "project.upload.meta": "длительность",
  "project.analyze": "Найти клипы",
  "project.analyze.hint": "Транскрипция и поиск клипов выполняются в фоне.",
  "project.analyzing": "В работе…",
  "project.transcript.title": "Транскрипт",
  "project.transcript.empty": "Транскрипт появится после анализа.",
  "project.transcript.language": "Язык",
  "project.transcript.provider": "Модель",
  "project.transcript.words": "слов",
  "project.candidates.title": "Кандидаты клипов",
  "project.candidates.empty": "Кандидатов пока нет. Запустите анализ.",
  "project.candidates.reanalyze": "Найти ещё клипы",
  "project.candidates.instructions": "Инструкция для редактора (необязательно)",
  "project.candidates.instructionsPlaceholder": "Например: только практические советы, без рекламы",
  "project.candidates.accept": "Принять",
  "project.candidates.reject": "Отклонить",
  "project.candidates.restore": "Вернуть в предложения",
  "project.candidates.score": "Редакторская оценка",
  "project.candidates.scoreNote": "Внутренняя оценка качества, не прогноз просмотров",
  "project.candidates.manual": "Вручную",
  "project.candidates.warnings": "Предупреждения",
  "project.candidates.explanation": "Почему этот момент",
  "project.segment.edit": "Исправить текст",
  "project.segment.save": "Сохранить",
  "project.segment.original": "Оригинал",
  "project.segment.edited": "Исправлено",
  "job.queued": "В очереди",
  "job.running": "Выполняется",
  "job.succeeded": "Готово",
  "job.failed": "Ошибка",
  "job.cancelled": "Отменено",
  "job.stage": "Этап",
  "error.generic": "Что-то пошло не так. Попробуйте ещё раз.",
  "error.unauthorized": "Войдите заново.",
  "project.player.empty": "Превью появится после загрузки файла.",
  "project.player.jump": "К началу",
  "project.player.playFragment": "Играть фрагмент",
  "project.player.pause": "Пауза",
  "project.bounds.title": "Границы клипа",
  "project.bounds.start": "Начало, с",
  "project.bounds.end": "Конец, с",
  "project.bounds.save": "Сохранить границы",
  "project.bounds.invalid": "Конец должен быть позже начала",
  "project.batch.selected": "выбрано",
  "project.batch.acceptSelected": "Принять выбранные",
  "project.batch.rejectSelected": "Отклонить выбранные",
  "project.batch.clear": "Снять выбор",
  "brandKit.title": "Brand Kit",
  "brandKit.subtitle": "Цвета, типографика и motion-пресет, которые используются в каждом ролике.",
  "brandKit.name": "Название бренда",
  "brandKit.primary": "Основной цвет",
  "brandKit.secondary": "Второй цвет",
  "brandKit.accent": "Акцентный цвет",
  "brandKit.font": "Шрифт",
  "brandKit.motionPreset": "Motion-пресет",
  "brandKit.logoPosition": "Положение логотипа",
  "brandKit.glossary": "Глоссарий бренда",
  "brandKit.glossaryHint": "По одному термину в строке — чтобы написание бренда было единым.",
  "brandKit.saved": "Сохранено",
  "media.title": "Медиатека",
  "media.subtitle": "Всё, что загружено в это рабочее пространство.",
  "media.empty": "Файлов пока нет.",
  "media.delete": "Удалить",
  "media.project": "Проект",
  "media.unattached": "Без проекта",
  "media.status": "Статус",
};

const DICTIONARIES: Record<Locale, Dictionary> = { en, ru };

interface I18nValue {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nValue | null>(null);

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  useEffect(() => {
    const stored = readLocale();
    if (stored) {
      setLocaleState(stored);
      return;
    }
    const browser = navigator.language.toLowerCase();
    setLocaleState(browser.startsWith("ru") ? "ru" : "en");
  }, []);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    writeLocale(next);
    document.documentElement.lang = next;
  }, []);

  const t = useCallback(
    (key: string, vars?: Record<string, string | number>) => {
      let value = DICTIONARIES[locale][key] ?? DICTIONARIES.en[key] ?? key;
      if (vars) {
        for (const [name, replacement] of Object.entries(vars)) {
          value = value.replaceAll(`{${name}}`, String(replacement));
        }
      }
      return value;
    },
    [locale],
  );

  const value = useMemo(() => ({ locale, setLocale, t }), [locale, setLocale, t]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const context = useContext(I18nContext);
  if (!context) throw new Error("useI18n must be used inside I18nProvider");
  return context;
}
