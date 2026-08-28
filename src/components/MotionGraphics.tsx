/**
 * MotionGraphics.tsx
 *
 * Animated motion graphics layer: lower thirds, title cards, CTA overlays
 * and step indicators. All sub-components are internal; only MotionGraphics
 * is exported.
 */

import {
  AbsoluteFill,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { MotionGraphicEventFrames } from "../lib/edl-to-remotion-props";

// ─── Props ────────────────────────────────────────────────────────────────────

interface MotionGraphicsProps {
  events: MotionGraphicEventFrames[];
}

// ─── LowerThird ──────────────────────────────────────────────────────────────

interface LowerThirdProps {
  text: string;
  subtext?: string;
  frame: number;
  totalFrames: number;
}

function LowerThird({ text, subtext, frame, totalFrames }: LowerThirdProps) {
  const { fps } = useVideoConfig();

  const slideIn = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 120, mass: 0.8 },
    durationInFrames: 20,
  });

  const slideOut = spring({
    frame: Math.max(0, frame - (totalFrames - 20)),
    fps,
    config: { damping: 14, stiffness: 120, mass: 0.8 },
    durationInFrames: 20,
  });

  const translateY = interpolate(slideIn - slideOut, [0, 1], [80, 0]);
  const opacity = interpolate(slideIn - slideOut, [0, 1], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          bottom: 240, // ~y: 1680 for 1920 canvas
          left: 0,
          right: 0,
          transform: `translateY(${translateY}px)`,
          opacity,
        }}
      >
        <div
          style={{
            display: "inline-flex",
            flexDirection: "column",
            background:
              "linear-gradient(to right, #FF6B00ee 0%, #FF6B0066 60%, transparent 100%)",
            borderLeft: "6px solid #FF6B00",
            padding: "18px 48px 18px 32px",
            maxWidth: "90%",
          }}
        >
          <span
            style={{
              fontFamily: "Inter, sans-serif",
              fontSize: 48,
              fontWeight: 700,
              color: "#FFFFFF",
              lineHeight: 1.2,
              textShadow: "0 2px 8px rgba(0,0,0,0.6)",
            }}
          >
            {text}
          </span>
          {subtext && (
            <span
              style={{
                fontFamily: "Inter, sans-serif",
                fontSize: 32,
                fontWeight: 400,
                color: "#FFFFFFcc",
                lineHeight: 1.3,
                marginTop: 6,
                textShadow: "0 1px 4px rgba(0,0,0,0.6)",
              }}
            >
              {subtext}
            </span>
          )}
        </div>
      </div>
    </AbsoluteFill>
  );
}

// ─── TitleCard ────────────────────────────────────────────────────────────────

interface TitleCardProps {
  text: string;
  frame: number;
  totalFrames: number;
}

function TitleCard({ text, frame, totalFrames }: TitleCardProps) {
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 12, stiffness: 100, mass: 1 },
    durationInFrames: 24,
  });

  const exitProgress = spring({
    frame: Math.max(0, frame - (totalFrames - 18)),
    fps,
    config: { damping: 12, stiffness: 100, mass: 1 },
    durationInFrames: 18,
  });

  const scale = interpolate(enter, [0, 1], [0.8, 1]);
  const opacity = Math.max(0, Math.min(1, enter - exitProgress));

  return (
    <AbsoluteFill
      style={{
        justifyContent: "center",
        alignItems: "center",
      }}
    >
      <div
        style={{
          transform: `scale(${scale})`,
          opacity,
          textAlign: "center",
          padding: "0 60px",
        }}
      >
        <span
          style={{
            fontFamily: "Inter, sans-serif",
            fontSize: 96,
            fontWeight: 800,
            color: "#FFFFFF",
            lineHeight: 1.15,
            textShadow:
              "0 4px 24px rgba(0,0,0,0.85), 0 1px 0 rgba(255,255,255,0.1)",
            display: "block",
          }}
        >
          {text}
        </span>
      </div>
    </AbsoluteFill>
  );
}

// ─── CtaOverlay ───────────────────────────────────────────────────────────────

interface CtaOverlayProps {
  text: string;
  frame: number;
  totalFrames: number;
}

function CtaOverlay({ text, frame }: CtaOverlayProps) {
  // Pulse: scale oscillates between 1.0 and 1.05
  const pulse = interpolate(
    Math.sin((frame / 30) * Math.PI * 2),
    [-1, 1],
    [1.0, 1.05]
  );

  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          bottom: 320, // ~y: 1600 for 1920 canvas
          left: 0,
          right: 0,
          display: "flex",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            transform: `scale(${pulse})`,
            background:
              "linear-gradient(135deg, #7B2FBE 0%, #A855F7 50%, #6D28D9 100%)",
            borderRadius: 40,
            padding: "24px 56px",
            boxShadow: "0 8px 32px rgba(123,47,190,0.6)",
          }}
        >
          <span
            style={{
              fontFamily: "Inter, sans-serif",
              fontSize: 56,
              fontWeight: 700,
              color: "#FFFFFF",
              letterSpacing: 0.5,
              textShadow: "0 2px 8px rgba(0,0,0,0.4)",
            }}
          >
            {text}
          </span>
        </div>
      </div>
    </AbsoluteFill>
  );
}

// ─── StepIndicator ────────────────────────────────────────────────────────────

interface StepIndicatorProps {
  text: string;
  step?: number;
  totalSteps?: number;
  frame: number;
  totalFrames: number;
}

function StepIndicator({ text, step, totalSteps, frame }: StepIndicatorProps) {
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 130, mass: 0.7 },
    durationInFrames: 18,
  });

  const opacity = interpolate(enter, [0, 1], [0, 1]);
  const translateX = interpolate(enter, [0, 1], [60, 0]);

  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          top: 180, // y: 180
          right: 200, // x: ~880 for 1080 canvas
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 10,
          opacity,
          transform: `translateX(${translateX}px)`,
        }}
      >
        {/* Step circle */}
        <div
          style={{
            width: 100,
            height: 100,
            borderRadius: "50%",
            background: "linear-gradient(135deg, #2563EB 0%, #3B82F6 100%)",
            boxShadow: "0 4px 20px rgba(37,99,235,0.6)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <span
            style={{
              fontFamily: "Inter, sans-serif",
              fontSize: 48,
              fontWeight: 800,
              color: "#FFFFFF",
              lineHeight: 1,
            }}
          >
            {step ?? 1}
          </span>
        </div>

        {/* Step label */}
        <span
          style={{
            fontFamily: "Inter, sans-serif",
            fontSize: 28,
            fontWeight: 600,
            color: "#FFFFFF",
            textShadow: "0 2px 8px rgba(0,0,0,0.7)",
            textAlign: "center",
            maxWidth: 180,
          }}
        >
          {text}
        </span>

        {/* Progress dots if totalSteps is given */}
        {totalSteps && totalSteps > 1 && (
          <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
            {Array.from({ length: totalSteps }).map((_, idx) => (
              <div
                key={idx}
                style={{
                  width: idx === (step ?? 1) - 1 ? 24 : 10,
                  height: 10,
                  borderRadius: 5,
                  background:
                    idx === (step ?? 1) - 1
                      ? "#3B82F6"
                      : "rgba(255,255,255,0.35)",
                  transition: "width 0.3s",
                }}
              />
            ))}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
}

// ─── MotionGraphics (main export) ─────────────────────────────────────────────

export function MotionGraphics({ events }: MotionGraphicsProps) {
  return (
    <AbsoluteFill>
      {events.map((event, i) => {
        const durationInFrames = event.toFrame - event.fromFrame;
        if (durationInFrames <= 0) return null;

        return (
          <Sequence
            key={i}
            from={event.fromFrame}
            durationInFrames={durationInFrames}
            layout="none"
          >
            <MotionGraphicInner event={event} totalFrames={durationInFrames} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
}

// Internal wrapper to access frame inside Sequence
function MotionGraphicInner({
  event,
  totalFrames,
}: {
  event: MotionGraphicEventFrames;
  totalFrames: number;
}) {
  const frame = useCurrentFrame();

  switch (event.type) {
    case "lower_third":
      return (
        <LowerThird
          text={event.text}
          subtext={event.subtext}
          frame={frame}
          totalFrames={totalFrames}
        />
      );
    case "title":
      return (
        <TitleCard text={event.text} frame={frame} totalFrames={totalFrames} />
      );
    case "cta":
      return (
        <CtaOverlay
          text={event.text}
          frame={frame}
          totalFrames={totalFrames}
        />
      );
    case "step_indicator":
      return (
        <StepIndicator
          text={event.text}
          step={event.step}
          totalSteps={event.totalSteps}
          frame={frame}
          totalFrames={totalFrames}
        />
      );
    default:
      return null;
  }
}
