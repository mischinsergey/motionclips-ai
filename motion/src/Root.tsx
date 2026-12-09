import { Composition } from "remotion";

import { ClipOverlay } from "./ClipOverlay";
import { defaultOverlayProps } from "./types";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="ClipOverlay"
      component={ClipOverlay}
      durationInFrames={defaultOverlayProps.durationInFrames}
      fps={defaultOverlayProps.fps}
      width={defaultOverlayProps.width}
      height={defaultOverlayProps.height}
      defaultProps={defaultOverlayProps}
      calculateMetadata={({ props }) => ({
        durationInFrames: props.durationInFrames,
        fps: props.fps,
        width: props.width,
        height: props.height,
      })}
    />
  );
};
