import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

import type { OverlayCard } from "./types";

const cardBase: React.CSSProperties = {
  position: "absolute",
  left: 110,
  right: 110,
  borderRadius: 26,
  padding: "34px 38px",
  fontFamily: "Segoe UI, Arial, sans-serif",
  color: "#FFFFFF",
  boxShadow: "0 24px 60px rgba(0,0,0,0.45)",
};

/** Карточки §7.5: Title, Quote, Number, List, Comparison, CTA. */
export const OverlayCards: React.FC<{
  cards: OverlayCard[];
  accent: string;
  scale: number;
}> = ({ cards, accent, scale }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <>
      {cards.map((card, index) => {
        if (frame < card.fromFrame || frame > card.toFrame) return null;
        const local = frame - card.fromFrame;
        const life = Math.max(1, card.toFrame - card.fromFrame);
        const enter = spring({ frame: local, fps, config: { damping: 200 }, durationInFrames: 16 });
        const exit = interpolate(local, [life - 10, life], [1, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
        const opacity = Math.min(enter, exit);
        const rise = interpolate(enter, [0, 1], [26 * scale, 0]);
        const style: React.CSSProperties = {
          ...cardBase,
          top: 560 * scale + rise,
          padding: `${34 * scale}px ${38 * scale}px`,
          borderRadius: 26 * scale,
          opacity,
          borderLeft: `${8 * scale}px solid ${accent}`,
          backgroundColor: "rgba(11,12,16,0.88)",
        };

        return (
          <div key={`${card.type}-${index}`} style={style}>
            {card.type === "title" && (
              <div style={{ fontSize: 58 * scale, fontWeight: 800, lineHeight: 1.15 }}>
                {card.title}
              </div>
            )}

            {card.type === "quote" && (
              <>
                <div style={{ fontSize: 30 * scale, color: accent, marginBottom: 10 * scale }}>
                  «
                </div>
                <div style={{ fontSize: 44 * scale, fontStyle: "italic", lineHeight: 1.25 }}>
                  {card.body}
                </div>
                {card.title && (
                  <div style={{ marginTop: 14 * scale, fontSize: 26 * scale, opacity: 0.7 }}>
                    {card.title}
                  </div>
                )}
              </>
            )}

            {card.type === "number" && (
              <div style={{ display: "flex", alignItems: "baseline", gap: 18 * scale }}>
                <div style={{ fontSize: 92 * scale, fontWeight: 800, color: accent }}>
                  {card.body}
                </div>
                <div style={{ fontSize: 34 * scale, opacity: 0.85 }}>{card.title}</div>
              </div>
            )}

            {card.type === "list" && (
              <>
                {card.title && (
                  <div style={{ fontSize: 34 * scale, fontWeight: 700, marginBottom: 12 * scale }}>
                    {card.title}
                  </div>
                )}
                {card.body.split("\n").filter(Boolean).map((line, lineIndex) => (
                  <div
                    key={lineIndex}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 12 * scale,
                      fontSize: 32 * scale,
                      marginTop: 8 * scale,
                    }}
                  >
                    <span
                      style={{
                        width: 12 * scale,
                        height: 12 * scale,
                        borderRadius: 999,
                        backgroundColor: accent,
                        display: "inline-block",
                      }}
                    />
                    {line}
                  </div>
                ))}
              </>
            )}

            {card.type === "comparison" && (
              <div style={{ display: "flex", gap: 20 * scale }}>
                {card.body.split("|").map((column, columnIndex) => (
                  <div key={columnIndex} style={{ flex: 1 }}>
                    <div
                      style={{
                        fontSize: 26 * scale,
                        textTransform: "uppercase",
                        letterSpacing: 1.5 * scale,
                        color: columnIndex === 0 ? "rgba(255,255,255,0.6)" : accent,
                        marginBottom: 8 * scale,
                      }}
                    >
                      {columnIndex === 0 ? "Было" : "Стало"}
                    </div>
                    <div style={{ fontSize: 30 * scale, lineHeight: 1.3 }}>{column.trim()}</div>
                  </div>
                ))}
              </div>
            )}

            {card.type === "cta" && (
              <div style={{ textAlign: "center" }}>
                <div style={{ fontSize: 46 * scale, fontWeight: 800 }}>{card.title}</div>
                {card.body && (
                  <div
                    style={{
                      marginTop: 20 * scale,
                      display: "inline-block",
                      backgroundColor: accent,
                      color: "#0B0C10",
                      fontWeight: 800,
                      fontSize: 30 * scale,
                      padding: `${14 * scale}px ${30 * scale}px`,
                      borderRadius: 999,
                    }}
                  >
                    {card.body}
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })}
    </>
  );
};
