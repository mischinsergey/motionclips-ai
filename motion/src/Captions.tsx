import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

import type { CaptionLineProps, CaptionWordProps, OverlayStyle } from "./types";

/** Насколько недавно была склейка: на ней блок субтитров получает лёгкий толчок. */
const cutKick = (frame: number, cuts: number[]) => {
  for (const cut of cuts) {
    const since = frame - cut;
    if (since >= 0 && since < 6) return interpolate(since, [0, 6], [1.045, 1]);
  }
  return 1;
};

const Word: React.FC<{
  word: CaptionWordProps;
  style: OverlayStyle;
  scale: number;
  lineStart: number;
}> = ({ word, style, scale, lineStart }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const active = frame >= word.fromFrame && frame < Math.max(word.toFrame, word.fromFrame + 2);
  const spoken = frame >= word.fromFrame;
  const local = frame - word.fromFrame;

  let opacity = 1;
  let wordScale = 1;
  let lift = 0;

  if (style.captionStyle === "pop") {
    // Слово появляется в момент, когда его произносят, с упругим «выпрыгиванием».
    if (!spoken) {
      opacity = 0;
    } else {
      const pop = spring({ frame: local, fps, config: { damping: 11, stiffness: 220, mass: 0.6 } });
      wordScale = interpolate(pop, [0, 1], [0.55, 1]);
      lift = interpolate(pop, [0, 1], [22 * scale, 0]);
      opacity = interpolate(local, [0, 2], [0, 1], { extrapolateRight: "clamp" });
    }
  } else if (style.captionStyle === "fade") {
    const since = frame - Math.min(word.fromFrame, lineStart + 2);
    opacity = spoken ? 1 : interpolate(since, [0, 6], [0.25, 0.45], { extrapolateRight: "clamp" });
  } else {
    // karaoke: строка видна целиком, ещё не сказанные слова приглушены.
    opacity = spoken ? 1 : 0.72;
  }

  const boxed = active && style.highlight === "box";
  if (active && style.captionStyle !== "fade") {
    // Плашка и так выделяет слово: сильный «толчок» заставил бы её наезжать на соседей.
    const bump = spring({ frame: local, fps, config: { damping: 14, stiffness: 260 } });
    const peak = boxed ? 1.04 : word.emphasis ? 1.14 : 1.07;
    wordScale *= interpolate(bump, [0, 1], [1, peak]);
  } else if (word.emphasis && spoken) {
    wordScale *= 1.06;
  }

  const accentText = (word.emphasis && spoken && !boxed) || (active && style.highlight === "color");
  const color = boxed ? "#0B0C10" : accentText ? style.accent : style.primary;
  const stroke = Math.max(2, style.fontSize * scale * 0.085);

  return (
    <span
      style={{
        display: "inline-block",
        position: "relative",
        // Поля одинаковые у всех слов: место под плашку зарезервировано, строка не «прыгает».
        margin: `0 ${style.fontSize * scale * 0.04}px`,
        padding: `${4 * scale}px ${style.fontSize * scale * 0.16}px`,
        borderRadius: 14 * scale,
        backgroundColor: boxed ? style.accent : "transparent",
        boxShadow: boxed ? `0 ${8 * scale}px ${24 * scale}px rgba(0,0,0,0.35)` : "none",
        color,
        opacity,
        transform: `translateY(${lift}px) scale(${wordScale})`,
        transformOrigin: "50% 70%",
        WebkitTextStroke: boxed ? "0px transparent" : `${stroke}px #000`,
        paintOrder: "stroke fill",
        textShadow: boxed ? "none" : `0 ${6 * scale}px ${18 * scale}px rgba(0,0,0,0.55)`,
      }}
    >
      {style.uppercase ? word.text.toUpperCase() : word.text}
    </span>
  );
};

/** Субтитры по словам: строка из 2–5 слов, каждое слово живёт по своему таймкоду. */
export const Captions: React.FC<{
  lines: CaptionLineProps[];
  style: OverlayStyle;
  cuts: number[];
  scale: number;
}> = ({ lines, style, cuts, scale }) => {
  const frame = useCurrentFrame();
  const { fps, height } = useVideoConfig();

  const line = lines.find((item) => frame >= item.fromFrame && frame < item.toFrame);
  if (!line) return null;

  const local = frame - line.fromFrame;
  const enter = spring({ frame: local, fps, config: { damping: 200 }, durationInFrames: 7 });
  const leaving = interpolate(frame, [line.toFrame - 3, line.toFrame], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const lineScale = interpolate(enter, [0, 1], [0.86, 1]) * cutKick(frame, cuts);

  return (
    <div
      style={{
        position: "absolute",
        left: 64 * scale,
        right: 64 * scale,
        top: height * style.captionY,
        transform: `translateY(-50%) scale(${lineScale})`,
        opacity: Math.min(enter, leaving),
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "center",
        alignItems: "center",
        rowGap: 6 * scale,
        fontFamily: style.font,
        fontWeight: style.weight,
        fontSize: style.fontSize * scale,
        lineHeight: 1.12,
        letterSpacing: style.uppercase ? 0.5 * scale : 0,
        textAlign: "center",
      }}
    >
      {line.words.map((word, index) => (
        <Word key={index} word={word} style={style} scale={scale} lineStart={line.fromFrame} />
      ))}
    </div>
  );
};
