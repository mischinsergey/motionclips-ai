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
};
