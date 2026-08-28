import {
  AbsoluteFill,
  Composition,
  type CalculateMetadataFunction,
  staticFile,
  continueRender,
  delayRender,
} from "remotion";
import { type Edl } from "./types/edl";
import { edlToRemotionProps, type ReelCompositionProps } from "./lib/edl-to-remotion-props";
import { VideoLayer } from "./components/VideoLayer";
import { CaptionLayer } from "./components/CaptionLayer";
import { ZoomLayer } from "./components/ZoomLayer";
import { MotionGraphics } from "./components/MotionGraphics";
import { SoundLayer } from "./components/SoundLayer";
import { SafeZoneOverlay } from "./components/SafeZoneOverlay";
import type { Caption } from "@remotion/captions";
import { useState, useEffect, useCallback } from "react";

// ─── Composição principal ────────────────────────────────────────────────────

export const ReelComposition: React.FC<ReelCompositionProps> = (props) => {
  const {
    videoSrc,
    captionsSrc,
    zoom,
    captionEvents,
    motionGraphics,
    soundEffects,
    music,
    durationInFrames,
    showSafeZones,
  } = props;

  const [captions, setCaptions] = useState<Caption[] | null>(null);
  const [handle] = useState(() => delayRender("Carregando captions..."));

  const fetchCaptions = useCallback(async () => {
    if (!captionsSrc) {
      continueRender(handle);
      return;
    }
    try {
      const response = await fetch(staticFile(captionsSrc));
      if (!response.ok) {
        console.warn(`Captions não encontradas: ${captionsSrc}`);
        continueRender(handle);
        return;
      }
      const data: Caption[] = await response.json();
      setCaptions(data);
      continueRender(handle);
    } catch (e) {
      console.warn("Erro ao carregar captions:", e);
      continueRender(handle);
    }
  }, [captionsSrc, handle]);

  useEffect(() => {
    fetchCaptions();
  }, [fetchCaptions]);

  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {/* Layer 1: Vídeo base */}
      <VideoLayer videoSrc={videoSrc} />

      {/* Layer 2: Zoom / punch-in (transforma todo o frame) */}
      <ZoomLayer zoom={zoom} />

      {/* Layer 3: Motion graphics (lower thirds, títulos, CTAs) */}
      <MotionGraphics events={motionGraphics} />

      {/* Layer 4: Legendas sincronizadas */}
      {captions && captions.length > 0 && (
        <CaptionLayer captions={captions} captionEvents={captionEvents} />
      )}

      {/* Layer 5: Áudio (música + SFX) */}
      <SoundLayer
        music={music}
        soundEffects={soundEffects}
        totalFrames={durationInFrames}
      />

      {/* Layer 6: Overlay de safe zones (apenas Studio) */}
      <SafeZoneOverlay show={showSafeZones} />
    </AbsoluteFill>
  );
};

// ─── calculateMetadata ────────────────────────────────────────────────────────

const calculateMetadata: CalculateMetadataFunction<Record<string, unknown>> = ({
  props,
}) => {
  const typedProps = props as unknown as ReelCompositionProps;
  return {
    durationInFrames: typedProps.durationInFrames || 900, // fallback: 30s @ 30fps
    fps: typedProps.fps || 30,
    width: typedProps.width || 1080,
    height: typedProps.height || 1920,
    props,
  };
};

// ─── Default props para Studio (preview sem EDL) ──────────────────────────────

const defaultProps: ReelCompositionProps = {
  videoSrc: "videos/sample_base.mp4",
  captionsSrc: "captions/sample.json",
  durationInFrames: 900, // 30s
  fps: 30,
  width: 1080,
  height: 1920,
  zoom: [],
  captionEvents: [],
  motionGraphics: [
    {
      fromFrame: 0,
      toFrame: 60,
      type: "title",
      text: "AI Video Editor",
      subtext: "Preview",
    },
  ],
  soundEffects: [],
  music: {
    track: "",
    volumeDb: -18,
    fadeInFrames: 30,
    fadeOutFrames: 60,
  },
  colorPreset: "neutral",
  showSafeZones: true, // Mostrar safe zones no Studio
};

// ─── Export da composição para Root.tsx ───────────────────────────────────────

export const MyComposition = () => {
  return (
    <Composition
      id="ReelComposition"
      component={ReelComposition as React.FC<Record<string, unknown>>}
      durationInFrames={defaultProps.durationInFrames}
      fps={defaultProps.fps}
      width={defaultProps.width}
      height={defaultProps.height}
      defaultProps={defaultProps as unknown as Record<string, unknown>}
      calculateMetadata={calculateMetadata}
    />
  );
};

// ─── Helper para uso programático (render.ts) ─────────────────────────────────

/**
 * Carrega um EDL JSON e converte para ReelCompositionProps.
 * Usado por scripts/render.ts.
 */
export function propsFromEdl(
  edl: Edl,
  videoName: string
): ReelCompositionProps {
  return edlToRemotionProps(edl, {
    videoPublicPath: `videos/${videoName}_base.mp4`,
    captionsPublicPath: `captions/${videoName}.json`,
    showSafeZones: false,
  });
}
