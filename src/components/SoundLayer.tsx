/**
 * SoundLayer.tsx
 *
 * Manages background music and sound effects.
 * Renders no visible elements — only <Audio> nodes.
 */

import { Audio, Sequence, staticFile } from "remotion";
import type { SoundEffectFrame } from "../lib/edl-to-remotion-props";

// ─── Props ────────────────────────────────────────────────────────────────────

interface SoundLayerProps {
  music: {
    track: string;
    volumeDb: number;
    fadeInFrames: number;
    fadeOutFrames: number;
  };
  soundEffects: SoundEffectFrame[];
  totalFrames: number;
}

// ─── Utilities ────────────────────────────────────────────────────────────────

/**
 * Converts a dBFS value to a linear gain factor (0 – 1+).
 * 0 dBFS → 1.0, -6 dBFS → ~0.5, -∞ dBFS → 0.
 */
function dbToLinear(db: number): number {
  return Math.pow(10, db / 20);
}

// Default SFX duration: 2 seconds at 30 fps = 60 frames
const SFX_DURATION_FRAMES = 60;

// ─── SoundLayer ───────────────────────────────────────────────────────────────

export function SoundLayer({
  music,
  soundEffects,
  totalFrames: _totalFrames,
}: SoundLayerProps) {
  return (
    <>
      {/* ── Background music ── */}
      {music.track !== "" && (
        <Audio
          src={staticFile(music.track)}
          volume={dbToLinear(music.volumeDb)}
        />
      )}

      {/* ── Sound effects ── */}
      {soundEffects.map((sfx, i) => (
        <Sequence
          key={i}
          from={sfx.atFrame}
          durationInFrames={SFX_DURATION_FRAMES}
          layout="none"
        >
          <Audio
            src={staticFile(`sfx/${sfx.type}.mp3`)}
            volume={dbToLinear(sfx.volumeDb)}
          />
        </Sequence>
      ))}
    </>
  );
}
