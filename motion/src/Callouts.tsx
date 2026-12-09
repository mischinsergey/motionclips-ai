import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

import type { Callout, OverlayStyle } from "./types";

const EMOJI_FONT = '"Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", sans-serif';
const DOWN_COLOR = "#EF4444";

/** Число из текста для счётчика: «8K $» → 8, «+40%» → 40. */
const parseNumber = (
  text: string,
): { value: number; prefix: string; suffix: string; decimals: number } | null => {
  const match = text.match(/^(\D*?)(\d+(?:[.,]\d+)?)(.*)$/);
  if (!match) return null;
  const raw = match[2].replace(",", ".");
  const value = Number(raw);
  if (!Number.isFinite(value)) return null;
  const decimals = raw.includes(".") ? raw.split(".")[1].length : 0;
  return { value, prefix: match[1], suffix: match[3], decimals };
};

const Counter: React.FC<{ text: string; local: number; color: string; size: number; font: string }> = ({
  text,
  local,
  color,
  size,
  font,
}) => {
  const parsed = parseNumber(text.trim());
  const progress = interpolate(local, [2, 20], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: (t) => 1 - Math.pow(1 - t, 3),
  });
  const shown = parsed
    ? `${parsed.prefix}${(parsed.value * progress).toFixed(parsed.decimals)}${parsed.suffix}`
    : text;
  return (
    <div
      style={{
        fontSize: size,
        fontWeight: 900,
        fontFamily: font,
        color,
        lineHeight: 1,
        whiteSpace: "nowrap",
        fontVariantNumeric: "tabular-nums",
      }}
    >
      {shown}
    </div>
  );
};

/** Эмодзи, которое «выпрыгивает» и слегка покачивается. */
const Emoji: React.FC<{ emoji: string; local: number; size: number; delay?: number }> = ({
  emoji,
  local,
  size,
  delay = 0,
}) => {
  const { fps } = useVideoConfig();
  const pop = spring({ frame: local - delay, fps, config: { damping: 9, stiffness: 200, mass: 0.7 } });
  const wobble = Math.sin((local - delay) / 6) * 4 * Math.min(1, Math.max(0, (local - delay) / 10));
  return (
    <span
      style={{
        display: "inline-block",
        fontFamily: EMOJI_FONT,
        fontSize: size,
        lineHeight: 1,
        transform: `scale(${interpolate(pop, [0, 1], [0.2, 1])}) rotate(${wobble}deg)`,
        opacity: Math.min(1, pop * 1.5),
      }}
    >
      {emoji}
    </span>
  );
};

/** Столбики растут по очереди, поверх рисуется линия тренда со стрелкой. */
const TrendChart: React.FC<{ direction: "up" | "down"; local: number; color: string; scale: number }> = ({
  direction,
  local,
  color,
  scale,
}) => {
  const { fps } = useVideoConfig();
  const heights = direction === "up" ? [0.28, 0.42, 0.55, 0.74, 1] : [1, 0.78, 0.6, 0.42, 0.26];
  const width = 300 * scale;
  const height = 210 * scale;
  const bar = 40 * scale;
  const gap = (width - bar * heights.length) / (heights.length - 1);
  const draw = interpolate(local, [10, 30], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const points = heights.map((h, index) => [index * (bar + gap) + bar / 2, height - h * height * 0.92]);
  const path = points.map(([x, y], index) => `${index === 0 ? "M" : "L"}${x},${y}`).join(" ");
  const last = points[points.length - 1];
  const before = points[points.length - 2];
  const angle = (Math.atan2(last[1] - before[1], last[0] - before[0]) * 180) / Math.PI;

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} style={{ overflow: "visible" }}>
      {heights.map((h, index) => {
        const grow = spring({ frame: local - 2 - index * 3, fps, config: { damping: 14, stiffness: 180 } });
        const barHeight = h * height * 0.92 * grow;
        return (
          <rect
            key={index}
            x={index * (bar + gap)}
            y={height - barHeight}
            width={bar}
            height={barHeight}
            rx={8 * scale}
            fill={color}
            opacity={0.35 + 0.13 * index}
          />
        );
      })}
      <path
        d={path}
        fill="none"
        stroke="#FFFFFF"
        strokeWidth={8 * scale}
        strokeLinecap="round"
        strokeLinejoin="round"
        pathLength={1}
        strokeDasharray={1}
        strokeDashoffset={1 - draw}
      />
      {draw > 0.95 && (
        <g transform={`translate(${last[0]},${last[1]}) rotate(${angle})`}>
          <path d={`M0,0 L${-26 * scale},${-14 * scale} L${-26 * scale},${14 * scale} Z`} fill="#FFFFFF" />
        </g>
      )}
    </svg>
  );
};

/** Плашки-образы без слов: число, эмодзи, график, было → стало. */
export const Callouts: React.FC<{ callouts: Callout[]; style: OverlayStyle; scale: number }> = ({
  callouts,
  style,
  scale,
}) => {
  const frame = useCurrentFrame();
  const { fps, height } = useVideoConfig();
  const card = callouts.find((item) => frame >= item.fromFrame && frame < item.toFrame);
  if (!card) return null;

  const local = frame - card.fromFrame;
  const enter = spring({ frame: local, fps, config: { damping: 13, stiffness: 170 } });
  const exit = interpolate(frame, [card.toFrame - 8, card.toFrame], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const accent = card.type === "trend" && card.direction === "down" ? DOWN_COLOR : style.accent;
  const font = style.font;
  // Эмодзи без подложки читаются лучше: у них свой цвет. Числам и графику нужна подложка.
  const bare = card.type === "emoji";

  return (
    <div
      style={{
        position: "absolute",
        top: height * (style.calloutY ?? 0.2),
        left: 60 * scale,
        right: 60 * scale,
        display: "flex",
        justifyContent: "center",
        opacity: Math.min(enter * 1.4, exit),
        transform: `translateY(-50%) translateY(${interpolate(enter, [0, 1], [40 * scale, 0])}px) scale(${
          interpolate(enter, [0, 1], [0.7, 1]) * interpolate(exit, [0, 1], [0.9, 1])
        })`,
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 28 * scale,
          padding: bare ? 0 : `${26 * scale}px ${40 * scale}px`,
          borderRadius: 36 * scale,
          backgroundColor: bare ? "transparent" : "rgba(10,11,15,0.82)",
          border: bare ? "none" : `${3 * scale}px solid ${accent}`,
          boxShadow: bare ? "none" : `0 ${20 * scale}px ${50 * scale}px rgba(0,0,0,0.45), 0 0 ${40 * scale}px ${accent}55`,
          filter: bare ? `drop-shadow(0 ${14 * scale}px ${24 * scale}px rgba(0,0,0,0.5))` : "none",
        }}
      >
        {card.type === "number" && (
          <>
            {card.emoji && <Emoji emoji={card.emoji} local={local} size={120 * scale} />}
            <Counter text={card.value} local={local} color={accent} size={128 * scale} font={font} />
          </>
        )}

        {card.type === "emoji" && (
          <div style={{ display: "flex", gap: 24 * scale }}>
            {Array.from(card.emoji).length > 0 &&
              splitEmoji(card.emoji).map((item, index) => (
                <Emoji key={index} emoji={item} local={local} size={210 * scale} delay={index * 5} />
              ))}
          </div>
        )}

        {card.type === "trend" && (
          <>
            <TrendChart direction={card.direction} local={local} color={accent} scale={scale} />
            <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 12 * scale }}>
              {card.emoji && <Emoji emoji={card.emoji} local={local} size={96 * scale} delay={6} />}
              {card.value && (
                <Counter text={card.value} local={local - 6} color={accent} size={96 * scale} font={font} />
              )}
            </div>
          </>
        )}

        {card.type === "compare" && (
          <>
            <Side text={card.left} local={local} scale={scale} font={font} muted />
            <Arrow local={local} color={accent} scale={scale} />
            <Side text={card.right} local={local - 10} scale={scale} font={font} color={accent} />
          </>
        )}
      </div>
    </div>
  );
};

/** Разбивает строку эмодзи на отдельные знаки, не разрывая составные (ZWJ, оттенки). */
const splitEmoji = (text: string): string[] => {
  const Segmenter = (Intl as unknown as { Segmenter?: new (l?: string, o?: object) => { segment: (t: string) => Iterable<{ segment: string }> } }).Segmenter;
  if (Segmenter) {
    return Array.from(new Segmenter(undefined, { granularity: "grapheme" }).segment(text))
      .map((part) => part.segment)
      .filter((part) => part.trim());
  }
  return [text];
};

const isNumeric = (text: string) => /\d/.test(text);

const Side: React.FC<{
  text: string;
  local: number;
  scale: number;
  font: string;
  muted?: boolean;
  color?: string;
}> = ({ text, local, scale, font, muted, color }) => {
  const { fps } = useVideoConfig();
  if (!isNumeric(text)) return <Emoji emoji={text} local={local} size={140 * scale} />;
  const appear = spring({ frame: local, fps, config: { damping: 14 } });
  return (
    <div
      style={{
        fontFamily: font,
        fontWeight: 900,
        fontSize: 96 * scale,
        lineHeight: 1,
        whiteSpace: "nowrap",
        color: muted ? "rgba(255,255,255,0.55)" : color,
        textDecoration: muted ? "line-through" : "none",
        textDecorationThickness: 6 * scale,
        opacity: appear,
        transform: `scale(${interpolate(appear, [0, 1], [0.6, 1])})`,
      }}
    >
      {text}
    </div>
  );
};

const Arrow: React.FC<{ local: number; color: string; scale: number }> = ({ local, color, scale }) => {
  const draw = interpolate(local, [4, 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const width = 110 * scale;
  return (
    <svg width={width} height={60 * scale} viewBox={`0 0 ${width} ${60 * scale}`}>
      <line
        x1={0}
        y1={30 * scale}
        x2={(width - 24 * scale) * draw}
        y2={30 * scale}
        stroke={color}
        strokeWidth={10 * scale}
        strokeLinecap="round"
      />
      {draw > 0.9 && (
        <path
          d={`M${width - 34 * scale},${8 * scale} L${width},${30 * scale} L${width - 34 * scale},${52 * scale} Z`}
          fill={color}
        />
      )}
    </svg>
  );
};
