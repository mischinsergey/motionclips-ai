import { Composition } from "remotion";

import { ClipOverlay } from "./ClipOverlay";
import { LogoStill } from "./LogoStill";
import { defaultOverlayProps } from "./types";

export const RemotionRoot: React.FC = () => {
  return (
    <>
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
    <Composition
      id="LogoStill"
      component={LogoStill}
      durationInFrames={1}
      fps={30}
      width={512}
      height={512}
      defaultProps={{ svg: "", size: 512 }}
      />
    </>
  );
};
