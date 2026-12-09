import type { OverlayProps } from "./types";

/** Статичный кадр логотипа: SVG из data URL растрируется Chromium в PNG. */
export const LogoStill: React.FC<{ svg: string; size: number }> = ({ svg, size }) => {
  return (
    <div style={{ width: size, height: size, backgroundColor: "transparent" }}>
      <img src={svg} width={size} height={size} style={{ objectFit: "contain" }} alt="" />
    </div>
  );
};

void ({} as OverlayProps | undefined);
