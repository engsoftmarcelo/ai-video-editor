/**
 * render.ts
 * ─────────
 * Script de renderização Remotion programática.
 *
 * Lê o EDL JSON e chama renderMedia() para gerar vídeos finais
 * para cada plataforma: TikTok, Instagram Reels, YouTube Shorts.
 *
 * Uso:
 *   npx tsx scripts/render.ts --video raw/video.mp4
 *   npx tsx scripts/render.ts --video raw/video.mp4 --platform tiktok
 *   npx tsx scripts/render.ts --video raw/video.mp4 --edl edits/video.json
 */

import path from "path";
import fs from "fs";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";
import type { Edl } from "../src/types/edl";
import { edlToRemotionProps } from "../src/lib/edl-to-remotion-props";

const PROJECT_ROOT = path.resolve(__dirname, "..");

// Platform-specific render settings
const PLATFORM_CONFIGS: Record<string, { width: number; height: number; fps: number; crf: number }> = {
  tiktok: { width: 1080, height: 1920, fps: 30, crf: 20 },
  instagram: { width: 1080, height: 1920, fps: 30, crf: 20 },
  shorts: { width: 1080, height: 1920, fps: 30, crf: 18 },
};

function parseArgs(): Record<string, string> {
  const args = process.argv.slice(2);
  const result: Record<string, string> = {};
  for (let i = 0; i < args.length; i++) {
    if (args[i].startsWith("--") && i + 1 < args.length) {
      result[args[i].slice(2)] = args[i + 1];
      i++;
    }
  }
  return result;
}

async function renderForPlatform(
  edl: Edl,
  videoName: string,
  platform: string,
  bundled: string,
): Promise<void> {
  const config = PLATFORM_CONFIGS[platform];
  if (!config) throw new Error(`Plataforma desconhecida: ${platform}`);

  const outDir = path.join(PROJECT_ROOT, "renders", platform);
  fs.mkdirSync(outDir, { recursive: true });
  const outputPath = path.join(outDir, `${videoName}.mp4`);

  // Build props from EDL
  const props = edlToRemotionProps(edl, {
    videoPublicPath: `videos/${videoName}_base.mp4`,
    captionsPublicPath: `captions/${videoName}.json`,
    showSafeZones: false,
  });

  console.log(`[render] ${platform}: selecionando composição...`);

  const composition = await selectComposition({
    serveUrl: bundled,
    id: "ReelComposition",
    inputProps: props,
  });

  console.log(`[render] ${platform}: renderizando ${composition.durationInFrames} frames...`);

  await renderMedia({
    composition,
    serveUrl: bundled,
    codec: "h264",
    outputLocation: outputPath,
    inputProps: props,
    crf: edl.export.crf ?? config.crf,
    pixelFormat: "yuv420p",
    audioBitrate: `${edl.export.audioBitrateKbps ?? 160}k`,
    onProgress: ({ progress }) => {
      const pct = Math.round(progress * 100);
      process.stdout.write(`\r[render] ${platform}: ${pct}%   `);
    },
  });

  console.log(`\n[render] ${platform}: ✓ ${outputPath}`);
  const sizeMb = fs.statSync(outputPath).size / (1024 * 1024);
  console.log(`[render] ${platform}: ${sizeMb.toFixed(2)}MB`);
}

async function main() {
  const args = parseArgs();

  const videoArg = args.video;
  if (!videoArg) {
    console.error("ERRO: --video é obrigatório");
    process.exit(1);
  }

  const videoPath = path.isAbsolute(videoArg)
    ? videoArg
    : path.join(PROJECT_ROOT, videoArg);
  const videoName = path.basename(videoPath, path.extname(videoPath));

  // Carregar EDL
  const edlPath = args.edl
    ? path.resolve(args.edl)
    : path.join(PROJECT_ROOT, "edits", `${videoName}.json`);

  if (!fs.existsSync(edlPath)) {
    console.error(`ERRO: EDL não encontrado: ${edlPath}`);
    console.error("Execute primeiro: python scripts/generate-edl.py --video ...");
    process.exit(1);
  }

  const edl: Edl = JSON.parse(fs.readFileSync(edlPath, "utf-8"));
  console.log(`[render] EDL carregado: ${edlPath}`);

  // Determinar plataformas
  const requestedPlatform = args.platform;
  const platforms = requestedPlatform
    ? [requestedPlatform]
    : (edl.export.platforms ?? ["tiktok", "instagram", "shorts"]);

  console.log(`[render] Plataformas: ${platforms.join(", ")}`);

  // Verificar que os arquivos base existem
  const baseVideoPublic = path.join(
    PROJECT_ROOT, "public", "videos", `${videoName}_base.mp4`
  );
  if (!fs.existsSync(baseVideoPublic)) {
    console.error(`ERRO: Vídeo base não encontrado: ${baseVideoPublic}`);
    console.error("Execute primeiro: python scripts/process-video.py --video ...");
    process.exit(1);
  }

  const captionsPublic = path.join(
    PROJECT_ROOT, "public", "captions", `${videoName}.json`
  );
  if (!fs.existsSync(captionsPublic)) {
    console.warn(`AVISO: Captions não encontradas: ${captionsPublic}`);
    console.warn("Execute: python scripts/transcribe.py --video ...");
  }

  // Bundle o projeto Remotion
  console.log(`[render] Fazendo bundle do projeto Remotion...`);
  const bundled = await bundle({
    entryPoint: path.join(PROJECT_ROOT, "src", "index.ts"),
    webpackOverride: (config) => config,
  });
  console.log(`[render] Bundle concluído`);

  // Renderizar para cada plataforma
  const startTime = Date.now();
  for (const platform of platforms) {
    const t0 = Date.now();
    await renderForPlatform(edl, videoName, platform, bundled);
    const elapsed = ((Date.now() - t0) / 1000).toFixed(1);
    console.log(`[render] ${platform}: ${elapsed}s`);
  }

  const totalElapsed = ((Date.now() - startTime) / 1000).toFixed(1);
  console.log(`\n[render] ✓ Todas as plataformas renderizadas em ${totalElapsed}s`);

  // Atualizar manifest
  const manifestPath = path.join(PROJECT_ROOT, "manifest.json");
  if (fs.existsSync(manifestPath)) {
    const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf-8"));
    const videoFilename = path.basename(videoPath);
    if (manifest.videos?.[videoFilename]) {
      manifest.videos[videoFilename].pipeline = {
        ...manifest.videos[videoFilename].pipeline,
        remotionRender: "done",
      };
      manifest.videos[videoFilename].renderPaths = platforms.map((p) => ({
        platform: p,
        path: path.join("renders", p, `${videoName}.mp4`),
      }));
      manifest.updatedAt = new Date().toISOString();
      fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2));
    }
  }
}

main().catch((err) => {
  console.error(`[render] ERRO: ${err.message}`);
  console.error(err.stack);
  process.exit(1);
});
