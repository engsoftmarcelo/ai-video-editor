/**
 * Converts EDL JSON into typed props for ReelComposition.
 *
 * Centralizes all frame-math so components only deal with frames,
 * never raw seconds.
 */

import type { Edl, ZoomEvent, CaptionEvent, MotionGraphicEvent, SoundEffect } from "../types/edl";

// ─── Frame-space types ────────────────────────────────────────────────────────

export interface ZoomEventFrames {
  fromFrame: number;
  toFrame: number;
  scale: number;
  anchorX: number;
  anchorY: number;
  type: ZoomEvent["type"];
}

export interface CaptionEventFrames {
  fromFrame: number;
  toFrame: number;
  text: string;
  highlightWords: string[];
  style?: CaptionEvent["style"];
}

export interface MotionGraphicEventFrames {
  fromFrame: number;
  toFrame: number;
  type: MotionGraphicEvent["type"];
  text: string;
  subtext?: string;
  step?: number;
  totalSteps?: number;
}

export interface SoundEffectFrame {
  atFrame: number;
  type: SoundEffect["type"];
  volumeDb: number;
}

export interface ReelCompositionProps {
  /** Absolute path to the intermediate base video (post-FFmpeg cuts) */
  videoSrc: string;
  /** Path to captions JSON in public/ folder */
  captionsSrc: string;
  /** Total composition duration in frames */
  durationInFrames: number;
  /** Frames per second */
  fps: 30 | 60;
  /** Canvas width (always 1080) */
  width: 1080;
  /** Canvas height (always 1920) */
  height: 1920;
  /** Zoom events in frame space */
  zoom: ZoomEventFrames[];
  /** Caption overlay events in frame space */
  captionEvents: CaptionEventFrames[];
  /** Motion graphic events in frame space */
  motionGraphics: MotionGraphicEventFrames[];
  /** Sound effect events in frame space */
  soundEffects: SoundEffectFrame[];
  /** Music track path (relative to public/) and volume */
  music: { track: string; volumeDb: number; fadeInFrames: number; fadeOutFrames: number };
  /** Color grading preset */
  colorPreset: string;
  /** Whether to show safe zone overlay (only in Studio) */
  showSafeZones: boolean;
}

// ─── Converter ────────────────────────────────────────────────────────────────

/**
 * Converts seconds to frames, rounding to nearest frame.
 */
function secToFrame(sec: number, fps: number): number {
  return Math.round(sec * fps);
}

/**
 * Converts an EDL JSON into ReelCompositionProps, performing all
 * seconds → frames conversions and resolving file paths.
 */
export function edlToRemotionProps(
  edl: Edl,
  opts: {
    /** Path to the intermediate video file (relative to public/) */
    videoPublicPath: string;
    /** Path to captions JSON (relative to public/) */
    captionsPublicPath: string;
    /** Show safe zone overlay (default: false) */
    showSafeZones?: boolean;
  }
): ReelCompositionProps {
  const fps = edl.export.fps;

  const durationInFrames = secToFrame(edl.durationSeconds, fps);

  const zoom: ZoomEventFrames[] = edl.zoom.map((z) => ({
    fromFrame: secToFrame(z.start, fps),
    toFrame: secToFrame(z.end, fps),
    scale: z.scale,
    anchorX: z.anchorX,
    anchorY: z.anchorY,
    type: z.type,
  }));

  const captionEvents: CaptionEventFrames[] = edl.captions.map((c) => ({
    fromFrame: secToFrame(c.start, fps),
    toFrame: secToFrame(c.end, fps),
    text: c.text,
    highlightWords: c.highlightWords,
    style: c.style,
  }));

  const motionGraphics: MotionGraphicEventFrames[] = edl.motionGraphics.map(
    (m) => ({
      fromFrame: secToFrame(m.start, fps),
      toFrame: secToFrame(m.end, fps),
      type: m.type,
      text: m.text,
      subtext: m.subtext,
      step: m.step,
      totalSteps: m.totalSteps,
    })
  );

  const soundEffects: SoundEffectFrame[] = edl.soundEffects.map((s) => ({
    atFrame: secToFrame(s.time, fps),
    type: s.type,
    volumeDb: s.volumeDb,
  }));

  const music = {
    track: edl.music.track === "none" ? "" : edl.music.track,
    volumeDb: edl.music.volumeDb,
    fadeInFrames: secToFrame(edl.music.fadeInSec, fps),
    fadeOutFrames: secToFrame(edl.music.fadeOutSec, fps),
  };

  return {
    videoSrc: opts.videoPublicPath,
    captionsSrc: opts.captionsPublicPath,
    durationInFrames,
    fps,
    width: 1080,
    height: 1920,
    zoom,
    captionEvents,
    motionGraphics,
    soundEffects,
    music,
    colorPreset: edl.color.preset,
    showSafeZones: opts.showSafeZones ?? false,
  };
}
