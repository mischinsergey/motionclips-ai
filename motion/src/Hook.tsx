import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

import type { HookProps, OverlayStyle } from "./types";

/** Заголовок-хук первых секунд: слова влетают по очереди на акцентной плашке. */
export const Hook: React.FC<{ hook: HookProps; style: OverlayStyle; scale: number }> = ({
  hook,
  style,
  scale,
}) => {
  const frame = useCurrentFrame();
  const { fps, height } = useVideoConfig();
  if (frame < hook.fromFrame || frame >= hook.toFrame) return null;

  const local = frame - hook.fromFrame;
  const enter = spring({ frame: local, fps, config: { damping: 13, stiffness: 170 } });
  const exit = interpolate(frame, [hook.toFrame - 9, hook.toFrame], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const words = hook.text.split(/\s+/).filter(Boolean);
  const size = (hook.text.length > 42 ? 54 : hook.text.length > 26 ? 62 : 72) * scale;

  return (
    <div
      style={{
        position: "absolute",
        top: height * style.calloutY,
        translate: "0 -50%",
        left: 70 * scale,
        right: 70 * scale,
        display: "flex",
        justifyContent: "center",
        opacity: exit,
        transform: `scale(${interpolate(enter, [0, 1], [0.7, 1]) * interpolate(exit, [0, 1], [0.92, 1])}) rotate(${interpolate(enter, [0, 1], [-6, -2])}deg)`,
      }}
    >
      <div
        style={{
          backgroundColor: style.accent,
          color: "#0B0C10",
          fontFamily: style.font,
          fontWeight: style.weight,
          fontSize: size,
          lineHeight: 1.1,
          textAlign: "center",
          padding: `${22 * scale}px ${30 * scale}px`,
          borderRadius: 20 * scale,
          maxWidth: 920 * scale,
          boxShadow: `0 ${16 * scale}px ${40 * scale}px rgba(0,0,0,0.4)`,
          textTransform: style.uppercase ? "uppercase" : "none",
        }}
      >
        {words.map((word, index) => {
          const appear = spring({
            frame: local - 3 - index * 2,
            fps,
            config: { damping: 14, stiffness: 240 },
          });
          return (
            <span
              key={index}
              style={{
                display: "inline-block",
                marginRight: index === words.length - 1 ? 0 : size * 0.26,
                opacity: appear,
                transform: `translateY(${interpolate(appear, [0, 1], [18 * scale, 0])}px)`,
              }}
            >
              {word}
            </span>
          );
        })}
      </div>
    </div>
  );
};
