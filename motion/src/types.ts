export type CardType =
  | "title"
  | "quote"
  | "number"
  | "list"
  | "comparison"
  | "cta";

export interface OverlayCard {
  type: CardType;
  title: string;
  /** Для number — само число, для list — пункты через перевод строки. */
  body: string;
  fromFrame: number;
  toFrame: number;
}

export interface OverlayProps {
  [key: string]: unknown;
  title: string;
  accent: string;
  brand: string;
  width: number;
  height: number;
  fps: number;
  durationInFrames: number;
  /** Сколько кадров держится плашка-хук. */
  hookFrames: number;
  /** Сколько кадров идёт финальная карточка с призывом. */
  ctaFrames: number;
  ctaText: string;
  showProgress: boolean;
  cards: OverlayCard[];
  /** Логотип бренда как data URL: файл не нужно копировать в public/. */
  logoDataUrl: string | null;
}

export const defaultOverlayProps: OverlayProps = {
  title: "Первый результат уже на следующий день",
  accent: "#F97316",
  brand: "MOTIONCLIPS",
  width: 1080,
  height: 1920,
  fps: 30,
  durationInFrames: 300,
  hookFrames: 72,
  ctaFrames: 90,
  ctaText: "Смотреть полностью",
  showProgress: true,
  logoDataUrl: null,
  cards: [
    {
      type: "number",
      title: "Запуск за",
      body: "1 день",
      fromFrame: 90,
      toFrame: 150,
    },
    {
      type: "list",
      title: "Что внутри",
      body: "План\nСъёмка\nМонтаж",
      fromFrame: 150,
      toFrame: 210,
    },
  ],
};
