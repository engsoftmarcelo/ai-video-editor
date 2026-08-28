#!/usr/bin/env python3
"""
transcribe.py
─────────────
Etapa 4 do pipeline: transcreve o áudio extraído.

Suporta dois provedores:
  - whisper  → usa @remotion/install-whisper-cpp via Node.js (local, gratuito)
  - gemini   → usa Gemini API (gemini-2.5-pro) para transcrição com timestamps

Saída: transcripts/{name}.json com Caption[] + metadata completa.

Uso:
  python scripts/transcribe.py --video raw/video.mp4
  python scripts/transcribe.py --video raw/video.mp4 --provider gemini
  python scripts/transcribe.py --video raw/video.mp4 --provider whisper --model medium
"""

import argparse
import json
import logging
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
AUDIO_DIR = PROJECT_ROOT / "audio"
TRANSCRIPTS_DIR = PROJECT_ROOT / "transcripts"
LOGS_DIR = PROJECT_ROOT / "logs"
MANIFEST_PATH = PROJECT_ROOT / "manifest.json"

# Carregar variáveis de ambiente
try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")


def setup_logging(video_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"transcribe_{video_name}_{timestamp}.log"

    logger = logging.getLogger(f"transcribe.{video_name}")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def transcribe_with_whisper_node(
    wav_path: Path, video_name: str, model: str, logger: logging.Logger
) -> dict:
    """
    Usa o script Node.js transcribe-whisper.ts para transcrever.
    O script instala Whisper.cpp, baixa o modelo e retorna captions JSON.
    """
    output_path = TRANSCRIPTS_DIR / f"{video_name}_raw_whisper.json"

    script_path = PROJECT_ROOT / "scripts" / "transcribe-whisper.ts"
    if not script_path.exists():
        raise FileNotFoundError(f"Script de transcrição não encontrado: {script_path}")

    cmd = [
        "npx",
        "tsx",
        str(script_path),
        "--audio", str(wav_path),
        "--output", str(output_path),
        "--model", model,
    ]

    logger.info(f"Iniciando Whisper.cpp (modelo: {model})")
    logger.info("Isso pode demorar na primeira vez (download do modelo)...")

    result = subprocess.run(
        cmd, capture_output=True, text=True, cwd=str(PROJECT_ROOT)
    )

    if result.returncode != 0:
        logger.error(f"Whisper falhou:\n{result.stderr[-2000:]}")
        raise RuntimeError(f"Whisper.cpp falhou: {result.stderr[-500:]}")

    logger.info("Whisper concluído")
    for line in result.stdout.strip().split("\n")[-5:]:
        logger.debug(f"  {line}")

    if not output_path.exists():
        raise FileNotFoundError(f"Output não gerado: {output_path}")

    with open(output_path, encoding="utf-8") as f:
        return json.load(f)


def transcribe_with_gemini(
    audio_path: Path, video_name: str, logger: logging.Logger
) -> dict:
    """
    Usa a Gemini API para transcrever o áudio com timestamps por palavra.
    Requer GEMINI_API_KEY no ambiente.
    """
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY não configurada. Adicione ao arquivo .env")

    try:
        import google.generativeai as genai
    except ImportError:
        raise ImportError(
            "Pacote google-genai não instalado. Execute: pip install google-genai"
        )

    genai.configure(api_key=GEMINI_API_KEY)

    logger.info(f"Fazendo upload do áudio para Gemini File API: {audio_path.name}")
    audio_file = genai.upload_file(str(audio_path))
    logger.info(f"Upload concluído. URI: {audio_file.uri}")

    model = genai.GenerativeModel("gemini-2.5-pro")

    prompt = """Transcreva este áudio com precisão máxima.

Retorne um JSON válido com a seguinte estrutura:
{
  "language": "pt",
  "fullText": "texto completo da transcrição",
  "durationMs": 12345,
  "words": [
    {"word": "palavra", "startMs": 0, "endMs": 500, "confidence": 0.98, "speaker": "SPEAKER_00"}
  ],
  "speakers": [
    {"speaker": "SPEAKER_00", "startMs": 0, "endMs": 5000, "text": "texto do segmento"}
  ]
}

Regras importantes:
- Transcreva verbatim (exatamente o que foi dito, incluindo hesitações como "ã", "eh", "né")
- Inclua timestamps precisos em milissegundos para cada palavra
- Identifique diferentes falantes se houver mais de um
- Use "SPEAKER_00", "SPEAKER_01", etc. para identificar falantes
- Retorne APENAS o JSON, sem texto adicional antes ou depois
"""

    logger.info("Enviando áudio para transcrição com Gemini 2.5 Pro...")
    response = model.generate_content([prompt, audio_file])
    logger.info("Resposta recebida da Gemini API")

    # Limpar resposta (remover blocos de código se presente)
    raw = response.text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    raw = raw.strip()

    gemini_data = json.loads(raw)

    # Limpar arquivo da API
    audio_file.delete()
    logger.info("Arquivo removido da Gemini File API")

    return gemini_data


def build_remotion_captions(words: list) -> list:
    """
    Converte word-level timestamps no formato Caption do @remotion/captions.
    Agrupa palavras por proximidade temporal para criar segmentos de legenda.
    """
    if not words:
        return []

    captions = []
    for word_data in words:
        word = word_data.get("word", "").strip()
        if not word:
            continue

        start_ms = word_data.get("startMs", 0)
        end_ms = word_data.get("endMs", start_ms + 300)
        confidence = word_data.get("confidence")

        # Adicionar espaço no início (exceto primeira palavra)
        text = f" {word}" if captions else word

        captions.append({
            "text": text,
            "startMs": start_ms,
            "endMs": end_ms,
            "timestampMs": start_ms,
            "confidence": confidence,
            "pageBreakAfter": False,
        })

    return captions


def normalize_transcript(raw_data: dict, provider: str, video_name: str, audio_path: Path) -> dict:
    """
    Normaliza dados de transcrição de qualquer provedor para o formato padrão.
    """
    words = raw_data.get("words", [])
    captions = build_remotion_captions(words)

    duration_ms = raw_data.get("durationMs", 0)
    if not duration_ms and words:
        duration_ms = words[-1].get("endMs", 0)

    return {
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "audioFile": str(audio_path.relative_to(PROJECT_ROOT)),
        "provider": provider,
        "language": raw_data.get("language", "pt"),
        "fullText": raw_data.get("fullText", ""),
        "words": words,
        "speakers": raw_data.get("speakers", []),
        "captions": captions,
        "durationMs": duration_ms,
    }


def update_manifest_stage(video_filename: str, stage: str, status: str, extra: dict = None):
    if not MANIFEST_PATH.exists():
        return
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        manifest = json.load(f)

    videos = manifest.get("videos", {})
    if video_filename in videos:
        if "pipeline" not in videos[video_filename]:
            videos[video_filename]["pipeline"] = {}
        videos[video_filename]["pipeline"][stage] = status
        if extra:
            videos[video_filename].update(extra)
        manifest["updatedAt"] = datetime.now(timezone.utc).isoformat()

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description="Transcreve áudio do vídeo")
    parser.add_argument("--video", required=True, help="Caminho para o vídeo (ex: raw/video.mp4)")
    parser.add_argument(
        "--provider",
        choices=["whisper", "gemini"],
        default=os.getenv("TRANSCRIPTION_PROVIDER", "whisper"),
        help="Provedor de transcrição (padrão: whisper)",
    )
    parser.add_argument(
        "--model",
        default=os.getenv("WHISPER_MODEL", "medium"),
        help="Modelo Whisper: tiny, base, small, medium, large (padrão: medium)",
    )
    args = parser.parse_args()

    video_path = PROJECT_ROOT / args.video if not os.path.isabs(args.video) else Path(args.video)
    video_name = video_path.stem
    video_filename = video_path.name

    logger = setup_logging(video_name)
    logger.info("=" * 60)
    logger.info(f"Transcrevendo: {video_path.name} (provedor: {args.provider})")
    logger.info("=" * 60)

    TRANSCRIPTS_DIR.mkdir(exist_ok=True)

    # Determinar arquivo de áudio
    wav_path = AUDIO_DIR / f"{video_name}.wav"
    m4a_path = AUDIO_DIR / f"{video_name}.m4a"

    if args.provider == "whisper":
        if not wav_path.exists():
            logger.error(f"WAV não encontrado: {wav_path}")
            logger.error("Execute primeiro: python scripts/extract-audio.py --video ...")
            sys.exit(1)
        audio_path = wav_path
    else:
        audio_path = m4a_path if m4a_path.exists() else wav_path
        if not audio_path.exists():
            logger.error(f"Áudio não encontrado. Execute extract-audio.py primeiro.")
            sys.exit(1)

    try:
        # Transcrever
        if args.provider == "whisper":
            raw_data = transcribe_with_whisper_node(wav_path, video_name, args.model, logger)
        else:
            raw_data = transcribe_with_gemini(audio_path, video_name, logger)

        # Normalizar para formato padrão
        transcript = normalize_transcript(raw_data, args.provider, video_name, audio_path)

        # Salvar transcript
        output_path = TRANSCRIPTS_DIR / f"{video_name}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(transcript, f, indent=2, ensure_ascii=False)

        logger.info(f"Transcrição salva: {output_path}")
        logger.info(f"Total de palavras: {len(transcript['words'])}")
        logger.info(f"Duração: {transcript['durationMs'] / 1000:.1f}s")
        logger.info(f"Idioma detectado: {transcript['language']}")

        # Também copiar captions para public/ (para Remotion)
        public_captions_dir = PROJECT_ROOT / "public" / "captions"
        public_captions_dir.mkdir(parents=True, exist_ok=True)
        public_captions_path = public_captions_dir / f"{video_name}.json"
        with open(public_captions_path, "w", encoding="utf-8") as f:
            json.dump(transcript["captions"], f, indent=2, ensure_ascii=False)
        logger.info(f"Captions copiadas para: {public_captions_path}")

        update_manifest_stage(
            video_filename, "transcribe", "done",
            {"transcriptPath": str(output_path.relative_to(PROJECT_ROOT))}
        )

    except Exception as e:
        logger.error(f"Transcrição falhou: {e}", exc_info=True)
        update_manifest_stage(video_filename, "transcribe", "error")
        sys.exit(1)


if __name__ == "__main__":
    main()
