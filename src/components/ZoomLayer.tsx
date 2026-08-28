import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { ZoomEventFrames } from '../lib/edl-to-remotion-props';

interface ZoomLayerProps {
  zoom: ZoomEventFrames[];
}

const SPRING_CONFIG = {
  damping: 20,
  stiffness: 200,
  mass: 0.8,
};

export const ZoomLayer: React.FC<ZoomLayerProps> = ({ zoom }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Find the first active zoom event for this frame
  const activeZoom = zoom.find(
    (z) => frame >= z.fromFrame && frame <= z.toFrame
  );

  if (!activeZoom) {
    return null;
  }

  const { fromFrame, toFrame, scale, anchorX, anchorY } = activeZoom;
  const duration = toFrame - fromFrame;

  // Spring entrance: ramp up to target scale
  const entranceSpring = spring({
    frame: frame - fromFrame,
    fps,
    config: SPRING_CONFIG,
  });

  // Spring exit: ramp back down to 1
  const exitFrameOffset = frame - (toFrame - Math.floor(duration * 0.25));
  const exitSpring =
    exitFrameOffset > 0
      ? spring({
          frame: exitFrameOffset,
          fps,
          config: SPRING_CONFIG,
        })
      : 0;

  // Interpolate scale: 1 → scale (entrance) then scale → 1 (exit)
  const currentScale =
    exitFrameOffset > 0
      ? interpolate(exitSpring, [0, 1], [scale, 1])
      : interpolate(entranceSpring, [0, 1], [1, scale]);

  // Compensatory translation to zoom toward anchor point
  const tx = (0.5 - anchorX) * (currentScale - 1) * 1080;
  const ty = (0.5 - anchorY) * (currentScale - 1) * 1920;

  return (
    <AbsoluteFill
      style={{
        transform: `scale(${currentScale}) translateX(${tx}px) translateY(${ty}px)`,
        transformOrigin: `${anchorX * 100}% ${anchorY * 100}%`,
      }}
    />
  );
};
