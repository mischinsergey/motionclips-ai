import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";

import { Callouts } from "./Callouts";
import { Captions } from "./Captions";
import { Hook } from "./Hook";
import type { OverlayProps } from "./types";

/**
 * Графический слой смонтированного клипа: хук, субтитры по словам, плашки по смыслу,
 * прогресс-бар и логотип. Рендерится в прозрачный ProRes 4444 и накладывается FFmpeg.
 */
export const ClipOverlay: React.FC<OverlayProps> = ({
  style,
  hook,
  captions,
  callouts,
  cuts,
  showProgress,
  logoDataUrl,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames, width } = useVideoConfig();
  const scale = width / 1080;
  const progress = Math.min(1, frame / Math.max(1, durationInFrames - 1));

  return (
    <AbsoluteFill style={{ backgroundColor: "transparent" }}>
      {showProgress && (
        <div
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            height: 10 * scale,
            width: `${progress * 100}%`,
            backgroundColor: style.accent,
            boxShadow: `0 0 ${16 * scale}px ${style.accent}`,
          }}
        />
      )}

      {logoDataUrl && (
        <img
          src={logoDataUrl}
          alt=""
          style={{
            position: "absolute",
            top: 240 * scale,
            right: 60 * scale,
            height: 72 * scale,
            objectFit: "contain",
            opacity: 0.9,
          }}
        />
      )}

      <Callouts callouts={callouts ?? []} style={style} scale={scale} />
      {hook && <Hook hook={hook} style={style} scale={scale} />}
      <Captions lines={captions ?? []} style={style} cuts={cuts ?? []} scale={scale} />
    </AbsoluteFill>
  );
};
