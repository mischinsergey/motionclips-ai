/**
 * Плашки-образы без слов: субтитры уже показывают речь, плашка показывает смысл картинкой.
 * number — эмодзи и число со счётчиком; emoji — 1–3 эмодзи; trend — график роста/падения;
 * compare — было → стало (числа или эмодзи).
 */
export type CalloutType = "number" | "emoji" | "trend" | "compare";

export interface Callout {
  type: CalloutType;
  emoji: string;
  value: string;
  left: string;
  right: string;
  direction: "up" | "down";
  fromFrame: number;
  toFrame: number;
}

export interface CaptionWordProps {
  text: string;
  fromFrame: number;
  toFrame: number;
  /** Ключевое слово строки: акцентный цвет и чуть крупнее. */
  emphasis: boolean;
}

export interface CaptionLineProps {
  fromFrame: number;
  toFrame: number;
  words: CaptionWordProps[];
}

export interface HookProps {
  text: string;
  fromFrame: number;
  toFrame: number;
}

export type CaptionStyle = "pop" | "karaoke" | "fade";
export type Highlight = "box" | "color" | "none";

export interface OverlayStyle {
  accent: string;
  primary: string;
  font: string;
  weight: number;
  /** Кегль субтитров в системе 1080×1920. */
  fontSize: number;
  uppercase: boolean;
  captionStyle: CaptionStyle;
  highlight: Highlight;
  /** Центр блока субтитров по вертикали, доля высоты. */
  captionY: number;
  /** Центр плашек по вертикали: там, где нет лиц и субтитров. */
  calloutY: number;
}

export interface OverlayProps {
  [key: string]: unknown;
  width: number;
  height: number;
  fps: number;
  durationInFrames: number;
  style: OverlayStyle;
  hook: HookProps | null;
  captions: CaptionLineProps[];
  callouts: Callout[];
  /** Кадры склеек: на них субтитр и графика получают лёгкий «толчок». */
  cuts: number[];
  showProgress: boolean;
}

const w = (text: string, fromFrame: number, toFrame: number, emphasis = false) => ({
  text,
  fromFrame,
  toFrame,
  emphasis,
});

export const defaultOverlayProps: OverlayProps = {
  width: 1080,
  height: 1920,
  fps: 30,
  durationInFrames: 240,
  style: {
    accent: "#F97316",
    primary: "#FFFFFF",
    font: '"Segoe UI Black", "Arial Black", Arial, sans-serif',
    weight: 900,
    fontSize: 92,
    uppercase: true,
    captionStyle: "pop",
    highlight: "box",
    captionY: 0.66,
    calloutY: 0.22,
  },
  hook: { text: "Как мы запустили продукт за один день", fromFrame: 0, toFrame: 66 },
  captions: [
    {
      fromFrame: 6,
      toFrame: 54,
      words: [w("Мы", 6, 14), w("запустили", 14, 30, true), w("продукт", 30, 54)],
    },
    {
      fromFrame: 58,
      toFrame: 110,
      words: [w("всего", 58, 70), w("за", 70, 78), w("1", 78, 92, true), w("день", 92, 110)],
    },
    {
      fromFrame: 116,
      toFrame: 200,
      words: [w("и", 116, 122), w("вот", 122, 134), w("что", 134, 146), w("получилось", 146, 200, true)],
    },
  ],
  callouts: [
    { type: "number", emoji: "📅", value: "1 дн", left: "", right: "", direction: "up", fromFrame: 70, toFrame: 140 },
    { type: "trend", emoji: "🚀", value: "x3", left: "", right: "", direction: "up", fromFrame: 150, toFrame: 230 },
  ],
  cuts: [58, 116],
  showProgress: true,
};
