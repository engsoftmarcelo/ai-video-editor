/**
 * Transcript types — shared between Python transcription scripts
 * and TypeScript Remotion components.
 *
 * Compatible with @remotion/captions Caption type and our EDL format.
 */

// ─── Word-level timestamp ─────────────────────────────────────────────────────

export interface WordTimestamp {
  word: string;
  startMs: number;
  endMs: number;
  confidence: number;
  speaker?: string;
}

// ─── Speaker segment (diarization) ───────────────────────────────────────────

export interface SpeakerSegment {
  speaker: string;
  startMs: number;
  endMs: number;
  text: string;
}

// ─── Remotion Caption (from @remotion/captions) ───────────────────────────────

export interface Caption {
  text: string;
  startMs: number;
  endMs: number;
  timestampMs: number | null;
  confidence: number | null;
  pageBreakAfter?: boolean;
}

// ─── Full transcript result ───────────────────────────────────────────────────

export interface TranscriptResult {
  /** ISO timestamp of transcription */
  createdAt: string;
  /** Source audio file path */
  audioFile: string;
  /** Transcription provider used */
  provider: "whisper" | "gemini" | "assemblyai";
  /** Whisper model used (if applicable) */
  model?: string;
  /** Detected language code (e.g. "pt", "en") */
  language: string;
  /** Full text of the transcript */
  fullText: string;
  /** Word-level timestamps */
  words: WordTimestamp[];
  /** Speaker segments (if diarization was performed) */
  speakers: SpeakerSegment[];
  /**
   * Remotion-compatible captions array.
   * Ready to be consumed by @remotion/captions utilities.
   */
  captions: Caption[];
  /** Duration of the audio in milliseconds */
  durationMs: number;
}

// ─── Silence detection (from FFmpeg silencedetect) ───────────────────────────

export interface SilenceSegment {
  startSec: number;
  endSec: number;
  durationSec: number;
}

// ─── Content segment (from AI analysis) ──────────────────────────────────────

export type SegmentType =
  | "hook"
  | "value"
  | "humor"
  | "cta"
  | "filler"
  | "error"
  | "repetition"
  | "silence"
  | "transition";

export interface ContentSegment {
  startSec: number;
  endSec: number;
  text: string;
  type: SegmentType;
  /** 0–10 score for overall quality/value */
  score: number;
  /** Score specifically for hook potential */
  hookScore: number;
  /** Score for viral potential */
  viralScore: number;
  /** Human-readable reason for the scores */
  reason: string;
  /** Whether this segment should be cut */
  shouldCut: boolean;
  /** Suggested zoom during this segment */
  suggestZoom: boolean;
}

// ─── AI Analysis result ───────────────────────────────────────────────────────

export interface AnalysisResult {
  /** ISO timestamp of analysis */
  createdAt: string;
  /** Source video file */
  videoFile: string;
  /** Gemini model used */
  model: string;
  /** Overall content type: "educational" | "vlog" | "tutorial" | "interview" | "entertainment" */
  contentType: string;
  /** Ideal final duration in seconds */
  idealDurationSec: number;
  /** Detected hook (first strong statement) */
  hookText: string;
  /** Overall hook strength 0–10 */
  hookScore: number;
  /** Overall viral potential 0–10 */
  viralScore: number;
  /** Detected speakers */
  speakers: string[];
  /** All content segments with scores */
  segments: ContentSegment[];
  /** Silence segments from FFmpeg */
  silences: SilenceSegment[];
  /** Suggested title */
  suggestedTitle: string;
  /** Suggested CTA */
  suggestedCta: string;
  /** Notes for the editor */
  editorNotes: string;
}
