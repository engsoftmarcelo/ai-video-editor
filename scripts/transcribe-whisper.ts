/**
 * transcribe-whisper.ts
 * ─────────────────────
 * Transcreve áudio usando Whisper.cpp via @remotion/install-whisper-cpp.
 *
 * Instala Whisper.cpp e o modelo automaticamente na primeira execução.
 * Salva captions no formato @remotion/captions Caption[].
 *
 * Uso:
 *   npx tsx scripts/transcribe-whisper.ts --audio audio/video.wav --output transcripts/video_raw_whisper.json
 *   npx tsx scripts/transcribe-whisper.ts --audio audio/video.wav --model small
 */

import path from "path";
import fs from "fs";
import {
  downloadWhisperModel,
  installWhisperCpp,
  transcribe,
  toCaptions,
} from "@remotion/install-whisper-cpp";

const PROJECT_ROOT = path.resolve(__dirname, "..");
const WHISPER_DIR = path.join(PROJECT_ROOT, "whisper.cpp");

// Parse CLI args
function parseArgs() {
  const args = process.argv.slice(2);
  const result: Record<string, string> = {};

  for (let i = 0; i < args.length; i++) {
    if (args[i].startsWith("--") && i + 1 < args.length) {
      const key = args[i].slice(2);
      result[key] = args[i + 1];
      i++;
    }
  }

  return result;
}

async function main() {
  const args = parseArgs();

  const audioPath = args.audio;
  const outputPath = args.output;
  const model = (args.model || process.env.WHISPER_MODEL || "medium") as
    | "tiny"
    | "tiny.en"
    | "base"
    | "base.en"
    | "small"
    | "small.en"
    | "medium"
    | "medium.en"
    | "large-v1"
    | "large-v2"
    | "large-v3"
    | "large-v3-turbo";

  const whisperVersion = "1.7.2";

  if (!audioPath) {
    console.error("ERRO: --audio é obrigatório");
    process.exit(1);
  }

  if (!outputPath) {
    console.error("ERRO: --output é obrigatório");
    process.exit(1);
  }

  if (!fs.existsSync(audioPath)) {
    console.error(`ERRO: Arquivo de áudio não encontrado: ${audioPath}`);
    process.exit(1);
  }

  console.log(`[transcribe-whisper] Iniciando...`);
  console.log(`[transcribe-whisper] Áudio: ${audioPath}`);
  console.log(`[transcribe-whisper] Modelo: ${model}`);
  console.log(`[transcribe-whisper] Versão Whisper.cpp: ${whisperVersion}`);

  // 1. Instalar Whisper.cpp (skip se já instalado)
  const modelPath = path.join(WHISPER_DIR, `ggml-${model}.bin`);

  if (!fs.existsSync(path.join(WHISPER_DIR, "main")) && 
      !fs.existsSync(path.join(WHISPER_DIR, "main.exe"))) {
    console.log(`[transcribe-whisper] Instalando Whisper.cpp em: ${WHISPER_DIR}`);
    await installWhisperCpp({
      to: WHISPER_DIR,
      version: whisperVersion,
    });
    console.log(`[transcribe-whisper] Whisper.cpp instalado`);
  } else {
    console.log(`[transcribe-whisper] Whisper.cpp já instalado`);
  }

  // 2. Baixar modelo (skip se já baixado)
  if (!fs.existsSync(modelPath)) {
    console.log(`[transcribe-whisper] Baixando modelo: ${model}`);
    await downloadWhisperModel({
      model,
      folder: WHISPER_DIR,
    });
    console.log(`[transcribe-whisper] Modelo baixado`);
  } else {
    console.log(`[transcribe-whisper] Modelo já disponível: ${modelPath}`);
  }

  // 3. Transcrever
  console.log(`[transcribe-whisper] Transcrevendo...`);

  const whisperOutput = await transcribe({
    model,
    whisperPath: WHISPER_DIR,
    whisperCppVersion: whisperVersion,
    inputPath: audioPath,
    tokenLevelTimestamps: true,
  });

  console.log(`[transcribe-whisper] Transcrição concluída`);
  console.log(`[transcribe-whisper] Segmentos: ${whisperOutput.transcription.length}`);

  // 4. Converter para formato Remotion Caption
  const { captions } = toCaptions({ whisperCppOutput: whisperOutput });

  // 5. Extrair texto completo e words (para o pipeline Python)
  const fullText = whisperOutput.transcription.map((seg) => seg.text).join(" ").trim();

  // Construir word-level timestamps a partir dos tokens
  const words: Array<{
    word: string;
    startMs: number;
    endMs: number;
    confidence: number;
  }> = [];

  for (const segment of whisperOutput.transcription) {
    for (const token of segment.tokens ?? []) {
      const word = token.text?.trim();
      if (!word || word.startsWith("[")) continue; // Pular tokens especiais

      words.push({
        word,
        startMs: Math.round((token.timestamps?.from ?? 0) * 1000),
        endMs: Math.round((token.timestamps?.to ?? 0) * 1000),
        confidence: token.p ?? 1.0,
      });
    }
  }

  // Duração estimada
  const lastSeg = whisperOutput.transcription[whisperOutput.transcription.length - 1];
  const durationMs = lastSeg
    ? Math.round(((lastSeg as any).offsets?.to ?? 0) * 10) // Whisper offsets em centissegundos → ms
    : 0;

  // 6. Montar output compatível com o pipeline Python
  const output = {
    language: (whisperOutput as any).language ?? "pt",
    fullText,
    durationMs,
    words,
    speakers: [], // Whisper.cpp não tem diarização nativa
    captions, // Caption[] pronto para Remotion
    _raw: {
      segmentCount: whisperOutput.transcription.length,
      model,
      whisperVersion,
    },
  };

  // 7. Salvar
  const outputDir = path.dirname(outputPath);
  fs.mkdirSync(outputDir, { recursive: true });
  fs.writeFileSync(outputPath, JSON.stringify(output, null, 2), "utf-8");

  console.log(`[transcribe-whisper] Salvo em: ${outputPath}`);
  console.log(`[transcribe-whisper] Texto total: ${fullText.length} chars`);
  console.log(`[transcribe-whisper] Words: ${words.length}`);
  console.log(`[transcribe-whisper] Captions: ${captions.length}`);
  console.log(`[transcribe-whisper] Duração estimada: ${(durationMs / 1000).toFixed(1)}s`);
}

main().catch((err) => {
  console.error(`[transcribe-whisper] ERRO: ${err.message}`);
  console.error(err.stack);
  process.exit(1);
});
