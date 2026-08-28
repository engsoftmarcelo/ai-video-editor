/**
 * CaptionLayer.tsx
 *
 * TikTok-style caption overlay with word-by-word highlight.
 * Uses @remotion/captions createTikTokStyleCaptions to split the
 * transcription into pages and highlights the active token.
 */

import {
  AbsoluteFill,
  Sequence,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { Caption, TikTokPage } from "@remotion/captions";
import { createTikTokStyleCaptions } from "@remotion/captions";
import type { CaptionEventFrames } from "../lib/edl-to-remotion-props";

// ─── Props ────────────────────────────────────────────────────────────────────

interface CaptionLayerProps {
  /** Remotion Caption array from transcription */
  captions: Caption[];
  /** Optional EDL overrides (reserved for future use) */
  captionEvents?: CaptionEventFrames[];
  style?: {
    fontSize?: number;
    fontWeight?: string | number;
    highlightColor?: string;
    textColor?: string;
    backgroundColor?: string;
  };
}

// ─── CaptionPage (internal) ───────────────────────────────────────────────────

interface CaptionPageProps {
  page: TikTokPage;
  fontSize: number;
  fontWeight: string | number;
  highlightColor: string;
  textColor: string;
  backgroundColor: string;
}

function CaptionPage({
  page,
  fontSize,
  fontWeight,
  highlightColor,
  textColor,
  backgroundColor,
}: CaptionPageProps) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Absolute time in milliseconds for this frame inside the Sequence
  const absoluteTimeMs = (frame / fps) * 1000;

  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          bottom: 360,
          left: "5%",
          right: "5%",
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
        }}
      >
        <div
          style={{
            backgroundColor,
            borderRadius: 12,
            padding: "12px 20px",
            textAlign: "center",
            whiteSpace: "pre",
          }}
        >
          {page.tokens.map((token, i) => {
            const isActive =
              absoluteTimeMs >= token.fromMs &&
              absoluteTimeMs <= token.toMs;

            return (
              <span
                key={i}
                style={{
                  fontFamily: "Inter, sans-serif",
                  fontSize,
                  fontWeight,
                  color: isActive ? highlightColor : textColor,
                  textShadow: isActive
                    ? `0 0 12px ${highlightColor}88, 0 2px 8px rgba(0,0,0,0.8)`
                    : "0 2px 8px rgba(0,0,0,0.8)",
                  display: "inline",
                }}
              >
                {token.text}
              </span>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
}

// ─── CaptionLayer (main export) ───────────────────────────────────────────────

export function CaptionLayer({
  captions,
  captionEvents: _captionEvents,
  style = {},
}: CaptionLayerProps) {
  const { fps, durationInFrames: totalFrames } = useVideoConfig();

  const {
    fontSize = 72,
    fontWeight = 800,
    highlightColor = "#FFE500",
    textColor = "#FFFFFF",
    backgroundColor = "rgba(0,0,0,0.55)",
  } = style;

  // Split captions into TikTok-style pages (max ~1.2 s of combined tokens)
  const { pages } = createTikTokStyleCaptions({
    captions,
    combineTokensWithinMilliseconds: 1200,
  });

  return (
    <AbsoluteFill>
      {pages.map((page, i) => {
        const nextPage = pages[i + 1];
        const startFrame = Math.round((page.startMs / 1000) * fps);
        const nextPageStartFrame = nextPage
          ? Math.round((nextPage.startMs / 1000) * fps)
          : totalFrames;
        const durationInFrames = Math.max(1, nextPageStartFrame - startFrame);

        return (
          <Sequence
            key={i}
            from={startFrame}
            durationInFrames={durationInFrames}
            layout="none"
          >
            <CaptionPage
              page={page}
              fontSize={fontSize}
              fontWeight={fontWeight}
              highlightColor={highlightColor}
              textColor={textColor}
              backgroundColor={backgroundColor}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
}
