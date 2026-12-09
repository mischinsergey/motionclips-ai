import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

import type { Callout, OverlayStyle } from "./types";

/** Число из текста для счётчика: «8 тысяч долларов» → 8, «25%» → 25. */
const parseNumber = (text: string): { value: number; prefix: string; suffix: string; decimals: number } | null => {
  const match = text.match(/^(\D*?)(\d+(?:[.,]\d+)?)(.*)$/);
  if (!match) return null;
  const raw = match[2].replace(",", ".");
  const value = Number(raw);
  if (!Number.isFinite(value)) return null;
  const decimals = raw.includes(".") ? raw.split(".")[1].length : 0;
  return { value, prefix: match[1], suffix: match[3], decimals };
};

const Counter: React.FC<{ text: string; local: number; accent: string; size: number }> = ({
  text,
  local,
  accent,
  size,
}) => {
  const parsed = parseNumber(text.trim());
  const progress = interpolate(local, [2, 22], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: (t) => 1 - Math.pow(1 - t, 3),
  });
  const shown = parsed
    ? `${parsed.prefix}${(parsed.value * progress).toFixed(parsed.decimals)}${parsed.suffix}`
    : text;
  return (
    <div style={{ fontSize: size, fontWeight: 900, color: accent, lineHeight: 1 }}>{shown}</div>
  );
};

/** Плашки по смыслу: число со счётчиком, цитата, список, было/стало. */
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
  const enter = spring({ frame: local, fps, config: { damping: 15, stiffness: 160 } });
  const exit = interpolate(frame, [card.toFrame - 8, card.toFrame], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const slide = interpolate(enter, [0, 1], [-120 * scale, 0]);
  const accent = style.accent;

  return (
    <div
      style={{
        position: "absolute",
        top: height * 0.2,
        left: 70 * scale,
        right: 70 * scale,
        display: "flex",
        justifyContent: "center",
        opacity: Math.min(enter, exit),
        transform: `translateX(${slide}px) scale(${interpolate(exit, [0, 1], [0.94, 1])})`,
      }}
    >
      <div
        style={{
          backgroundColor: "rgba(10,11,15,0.86)",
          border: `${2 * scale}px solid rgba(255,255,255,0.08)`,
          borderLeft: `${10 * scale}px solid ${accent}`,
          borderRadius: 26 * scale,
          padding: `${30 * scale}px ${38 * scale}px`,
          color: "#FFFFFF",
          fontFamily: style.font,
          fontWeight: Math.min(style.weight, 800),
          boxShadow: `0 ${24 * scale}px ${60 * scale}px rgba(0,0,0,0.45)`,
          maxWidth: 900 * scale,
          minWidth: 420 * scale,
        }}
      >
        {card.type === "number" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 * scale }}>
            <Counter text={card.body} local={local} accent={accent} size={104 * scale} />
            {card.title && (
              <div style={{ fontSize: 34 * scale, opacity: 0.85, fontWeight: 700 }}>{card.title}</div>
            )}
          </div>
        )}

        {card.type === "title" && (
          <div style={{ fontSize: 56 * scale, lineHeight: 1.12 }}>{card.title || card.body}</div>
        )}

        {card.type === "quote" && (
          <div style={{ display: "flex", gap: 16 * scale }}>
            <div style={{ fontSize: 110 * scale, color: accent, lineHeight: 0.8, fontFamily: "Georgia, serif" }}>
              “
            </div>
            <div style={{ fontSize: 46 * scale, lineHeight: 1.2, paddingTop: 8 * scale }}>{card.body}</div>
          </div>
        )}

        {card.type === "list" && (
          <div>
            {card.title && (
              <div
                style={{
                  fontSize: 30 * scale,
                  textTransform: "uppercase",
                  letterSpacing: 2 * scale,
                  color: accent,
                  marginBottom: 14 * scale,
                }}
              >
                {card.title}
              </div>
            )}
            {card.body
              .split("\n")
              .filter(Boolean)
              .slice(0, 4)
              .map((item, index) => {
                const appear = spring({ frame: local - 6 - index * 5, fps, config: { damping: 16 } });
                return (
                  <div
                    key={index}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 16 * scale,
                      fontSize: 46 * scale,
                      marginTop: 12 * scale,
                      opacity: appear,
                      transform: `translateX(${interpolate(appear, [0, 1], [40 * scale, 0])}px)`,
                    }}
                  >
                    <span
                      style={{
                        minWidth: 44 * scale,
                        height: 44 * scale,
                        borderRadius: 999,
                        backgroundColor: accent,
                        color: "#0B0C10",
                        fontSize: 26 * scale,
                        display: "inline-flex",
                        alignItems: "center",
                        justifyContent: "center",
                      }}
                    >
                      {index + 1}
                    </span>
                    {item}
                  </div>
                );
              })}
          </div>
        )}

        {card.type === "comparison" && (
          <div style={{ display: "flex", alignItems: "stretch", gap: 20 * scale }}>
            {card.body
              .split("|")
              .slice(0, 2)
              .map((column, index) => {
                const appear = spring({ frame: local - 4 - index * 8, fps, config: { damping: 16 } });
                return (
                  <React.Fragment key={index}>
                    {index === 1 && (
                      <div style={{ alignSelf: "center", fontSize: 60 * scale, color: accent, opacity: appear }}>→</div>
                    )}
                    <div style={{ flex: 1, opacity: appear }}>
                      <div
                        style={{
                          fontSize: 44 * scale,
                          lineHeight: 1.2,
                          color: index === 0 ? "rgba(255,255,255,0.6)" : "#FFFFFF",
                          textDecoration: index === 0 ? "line-through" : "none",
                          textDecorationColor: "rgba(255,255,255,0.35)",
                        }}
                      >
                        {column.trim()}
                      </div>
                    </div>
                  </React.Fragment>
                );
              })}
          </div>
        )}
      </div>
    </div>
  );
};
