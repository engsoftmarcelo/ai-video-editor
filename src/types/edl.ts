import { z } from "zod";

// ─── Sub-schemas ──────────────────────────────────────────────────────────────

export const CutSchema = z.object({
  /** Start time in seconds (from original raw video) */
  start: z.number().nonnegative(),
  /** End time in seconds (from original raw video) */
  end: z.number().positive(),
  /** Optional label for logging */
  label: z.string().optional(),
});

export const ZoomEventSchema = z.object({
  start: z.number().nonnegative(),
  end: z.number().positive(),
  /** Scale factor: 1.0 = no zoom, 1.25 = 25% punch-in */
  scale: z.number().min(1.0).max(3.0).default(1.25),
  /** Horizontal anchor 0–1 (0 = left, 0.5 = center, 1 = right) */
  anchorX: z.number().min(0).max(1).default(0.5),
  /** Vertical anchor 0–1 (0 = top, 0.5 = center, 1 = bottom) */
  anchorY: z.number().min(0).max(1).default(0.3),
  /** "punch_in" | "punch_out" | "pan" */
  type: z.enum(["punch_in", "punch_out", "pan"]).default("punch_in"),
});

export const CaptionEventSchema = z.object({
  start: z.number().nonnegative(),
  end: z.number().positive(),
  text: z.string(),
  /** Words to highlight in accent color */
  highlightWords: z.array(z.string()).default([]),
  /** Override caption style for this segment */
  style: z
    .object({
      color: z.string().optional(),
      fontSize: z.number().optional(),
      fontWeight: z.union([z.string(), z.number()]).optional(),
    })
    .optional(),
});

export const BrollEventSchema = z.object({
  start: z.number().nonnegative(),
  end: z.number().positive(),
  /** Text prompt for AI-generated B-roll or description for manual selection */
  prompt: z.string(),
  /** Resolved file path (filled after B-roll is acquired) */
  filePath: z.string().optional(),
});

export const MusicSchema = z.object({
  /** Path relative to project root, or name of preset track */
  track: z.string().default("none"),
  /** Volume in dBFS (e.g. -18 means -18dB relative to full scale) */
  volumeDb: z.number().max(0).default(-18),
  /** Fade in duration in seconds */
  fadeInSec: z.number().nonnegative().default(1),
  /** Fade out duration in seconds */
  fadeOutSec: z.number().nonnegative().default(2),
});

export const SoundEffectSchema = z.object({
  /** Time in seconds to trigger the SFX */
  time: z.number().nonnegative(),
  /** Type of SFX: "whoosh" | "pop" | "swoosh" | "ding" | "bass_drop" */
  type: z.enum(["whoosh", "pop", "swoosh", "ding", "bass_drop"]),
  volumeDb: z.number().max(0).default(-6),
});

export const TransitionSchema = z.object({
  /** Time in seconds (between cuts) where the transition occurs */
  time: z.number().nonnegative(),
  /** "cut" | "fade" | "swipe_left" | "swipe_right" */
  type: z.enum(["cut", "fade", "swipe_left", "swipe_right"]).default("cut"),
  durationSec: z.number().nonnegative().default(0.2),
});

export const ColorSchema = z.object({
  /**
   * Named preset: "neutral" | "warm" | "cool" | "cinematic" | "vibrant"
   * or path to a .cube LUT file
   */
  preset: z.string().default("neutral"),
  /** Overall brightness adjustment -1 to 1 */
  brightness: z.number().min(-1).max(1).default(0),
  /** Contrast adjustment -1 to 1 */
  contrast: z.number().min(-1).max(1).default(0),
  /** Saturation multiplier 0–2 */
  saturation: z.number().min(0).max(2).default(1),
});

export const MotionGraphicEventSchema = z.object({
  start: z.number().nonnegative(),
  end: z.number().positive(),
  /** "lower_third" | "title" | "cta" | "step_indicator" | "progress_bar" */
  type: z.enum([
    "lower_third",
    "title",
    "cta",
    "step_indicator",
    "progress_bar",
  ]),
  text: z.string(),
  subtext: z.string().optional(),
  /** Step number for step_indicator */
  step: z.number().optional(),
  totalSteps: z.number().optional(),
});

export const ExportSchema = z.object({
  platforms: z
    .array(z.enum(["tiktok", "instagram", "shorts"]))
    .default(["tiktok", "instagram", "shorts"]),
  fps: z.union([z.literal(30), z.literal(60)]).default(30),
  /**
   * H.264 CRF (0-51). Lower = better quality.
   * Recommended: 18-23 for social media.
   */
  crf: z.number().int().min(0).max(51).default(20),
  /** Video bitrate in kbps (overrides CRF if set) */
  bitrateKbps: z.number().optional(),
  /** Audio bitrate in kbps */
  audioBitrateKbps: z.number().default(160),
});

// ─── Root EDL Schema ──────────────────────────────────────────────────────────

export const EdlSchema = z.object({
  /** Schema version for forward compatibility */
  version: z.string().default("1.0"),
  /** Path to the raw source video (relative to project root) */
  video: z.string(),
  /** Always 9:16 for vertical content */
  format: z.literal("9:16").default("9:16"),
  /** Total duration in seconds (after all cuts are applied) */
  durationSeconds: z.number().positive(),
  /** Ordered list of segments to keep from the raw video */
  cuts: z.array(CutSchema).min(1),
  /** Zoom / punch-in events (timeline relative to edited video) */
  zoom: z.array(ZoomEventSchema).default([]),
  /** Caption events (timeline relative to edited video) */
  captions: z.array(CaptionEventSchema).default([]),
  /** B-roll insertion points */
  broll: z.array(BrollEventSchema).default([]),
  /** Background music settings */
  music: MusicSchema.default({ track: 'none', volumeDb: -18, fadeInSec: 1, fadeOutSec: 2 }),
  /** Sound effects */
  soundEffects: z.array(SoundEffectSchema).default([]),
  /** Cut transitions */
  transitions: z.array(TransitionSchema).default([]),
  /** Color grading */
  color: ColorSchema.default({ preset: 'neutral', brightness: 0, contrast: 0, saturation: 1 }),
  /** Animated motion graphics overlays */
  motionGraphics: z.array(MotionGraphicEventSchema).default([]),
  /** Export settings */
  export: ExportSchema.default({ platforms: ['tiktok', 'instagram', 'shorts'], fps: 30, crf: 20, audioBitrateKbps: 160 }),
  /** AI-generated metadata */
  metadata: z
    .object({
      title: z.string().optional(),
      description: z.string().optional(),
      hashtags: z.array(z.string()).default([]),
      hookScore: z.number().min(0).max(10).optional(),
      viralScore: z.number().min(0).max(10).optional(),
    })
    .optional(),
});

// ─── TypeScript Types ─────────────────────────────────────────────────────────

export type Cut = z.infer<typeof CutSchema>;
export type ZoomEvent = z.infer<typeof ZoomEventSchema>;
export type CaptionEvent = z.infer<typeof CaptionEventSchema>;
export type BrollEvent = z.infer<typeof BrollEventSchema>;
export type Music = z.infer<typeof MusicSchema>;
export type SoundEffect = z.infer<typeof SoundEffectSchema>;
export type Transition = z.infer<typeof TransitionSchema>;
export type Color = z.infer<typeof ColorSchema>;
export type MotionGraphicEvent = z.infer<typeof MotionGraphicEventSchema>;
export type Export = z.infer<typeof ExportSchema>;
export type Edl = z.infer<typeof EdlSchema>;
