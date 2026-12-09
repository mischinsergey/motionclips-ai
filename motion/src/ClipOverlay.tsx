import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

import { OverlayCards } from "./Cards";
import type { OverlayProps } from "./types";

/**
 * Графический слой клипа: прогресс-бар, плашка-хук, бренд-чип и финальная CTA-карточка.
 * Рендерится в прозрачный WebM и накладывается на видео в FFmpeg.
 */
export const ClipOverlay: React.FC<OverlayProps> = ({
  title,
  accent,
  brand,
  ctaText,
  hookFrames,
  ctaFrames,
  showProgress,
  cards,
  logoDataUrl,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width, height } = useVideoConfig();

  const scale = width / 1080;
  const hookIn = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 14 });
  const hookOut = interpolate(frame, [hookFrames - 12, hookFrames], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const hookOpacity = Math.min(hookIn, hookOut);
  const hookRise = interpolate(hookIn, [0, 1], [28 * scale, 0]);

  const ctaStart = durationInFrames - ctaFrames;
  const ctaIn = spring({
    frame: frame - ctaStart,
    fps,
    config: { damping: 200 },
    durationInFrames: 18,
  });
  const ctaOpacity = frame >= ctaStart ? ctaIn : 0;

  const progress = Math.min(1, frame / Math.max(1, durationInFrames - 1));

  return (
    <AbsoluteFill style={{ backgroundColor: "transparent" }}>
      {showProgress && (
        <div
          style={{
            position: "absolute",
            top: 210 * scale,
            left: 0,
            height: 8 * scale,
            width: `${progress * 100}%`,
            backgroundColor: accent,
            opacity: 0.95,
            borderTopRightRadius: 8 * scale,
            borderBottomRightRadius: 8 * scale,
          }}
        />
      )}

      <div
        style={{
          position: "absolute",
          top: 250 * scale + hookRise,
          left: 60 * scale,
          right: 60 * scale,
          opacity: hookOpacity,
          display: "flex",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            backgroundColor: accent,
            color: "#0B0C10",
            fontFamily: "Segoe UI, Arial, sans-serif",
            fontWeight: 800,
            fontSize: 54 * scale,
            lineHeight: 1.15,
            padding: `${18 * scale}px ${26 * scale}px`,
            borderRadius: 14 * scale,
            maxWidth: 900 * scale,
            boxShadow: `0 ${10 * scale}px ${30 * scale}px rgba(0,0,0,0.35)`,
          }}
        >
          {title}
        </div>
      </div>

      <OverlayCards cards={cards ?? []} accent={accent} scale={scale} />

      {logoDataUrl && (
        <img
          src={logoDataUrl}
          alt=""
          style={{
            position: "absolute",
            top: 90 * scale,
            right: 60 * scale,
            height: 84 * scale,
            objectFit: "contain",
            opacity: 0.95,
          }}
        />
      )}

      <div
        style={{
          position: "absolute",
          bottom: 430 * scale,
          left: 60 * scale,
          backgroundColor: "rgba(11,12,16,0.72)",
          color: "#F5F5F5",
          fontFamily: "Segoe UI, Arial, sans-serif",
          fontWeight: 700,
          fontSize: 30 * scale,
          letterSpacing: 2 * scale,
          padding: `${12 * scale}px ${18 * scale}px`,
          borderRadius: 10 * scale,
          border: `2px solid ${accent}`,
        }}
      >
        {brand}
      </div>

      {ctaOpacity > 0 && (
        <AbsoluteFill
          style={{
            backgroundColor: "rgba(11,12,16,0.85)",
            opacity: ctaOpacity * 0.96,
            justifyContent: "center",
            alignItems: "center",
          }}
        >
          <div
            style={{
              color: "#FFFFFF",
              fontFamily: "Segoe UI, Arial, sans-serif",
              fontSize: 62 * scale,
              fontWeight: 800,
              textAlign: "center",
              padding: `0 ${70 * scale}px`,
              transform: `scale(${interpolate(ctaIn, [0, 1], [0.92, 1])})`,
            }}
          >
            {ctaText}
          </div>
          <div
            style={{
              marginTop: 34 * scale,
              backgroundColor: accent,
              color: "#0B0C10",
              fontFamily: "Segoe UI, Arial, sans-serif",
              fontSize: 34 * scale,
              fontWeight: 800,
              padding: `${16 * scale}px ${34 * scale}px`,
              borderRadius: 999,
            }}
          >
            {brand}
          </div>
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};
