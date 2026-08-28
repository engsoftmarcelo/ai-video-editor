#!/usr/bin/env python3
"""
extract-audio.py
────────────────
Etapa 3 do pipeline: extrai áudio do vídeo bruto.

Gera dois formatos:
  - audio/{name}.wav  → 16kHz, mono, PCM para Whisper
  - audio/{name}.m4a  → AAC 192k, stereo para outras APIs (Gemini, etc.)

Uso:
  python scripts/extract-audio.py --video raw/video.mp4
  python scripts/extract-audio.py --video raw/video.mp4 --format wav
  python scripts/extract-audio.py --video raw/video.mp4 --format both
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
LOGS_DIR = PROJECT_ROOT / "logs"
MANIFEST_PATH = PROJECT_ROOT / "manifest.json"


def setup_logging(video_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"extract_audio_{video_name}_{timestamp}.log"

    logger = logging.getLogger(f"extract-audio.{video_name}")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def extract_wav(video_path: Path, output_path: Path, logger: logging.Logger) -> bool:
    """
    Extrai áudio como WAV 16kHz mono — formato ideal para Whisper.cpp.
    """
    cmd = [
        "ffmpeg",
        "-i", str(video_path),
        "-vn",                  # sem vídeo
        "-acodec", "pcm_s16le", # PCM 16-bit little-endian
        "-ar", "16000",         # 16kHz (requerido pelo Whisper)
        "-ac", "1",             # mono
        "-y",                   # sobrescrever saída
        str(output_path),
    ]

    logger.info(f"Extraindo WAV 16kHz: {output_path.name}")
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        logger.error(f"ffmpeg WAV falhou:\n{result.stderr[-1000:]}")
        return False

    size_mb = output_path.stat().st_size / (1024 * 1024)
    logger.info(f"WAV extraído: {output_path.name} ({size_mb:.2f}MB)")
    return True


def extract_m4a(video_path: Path, output_path: Path, logger: logging.Logger) -> bool:
    """
    Extrai áudio como M4A/AAC stereo — formato para APIs de nuvem.
    """
    cmd = [
        "ffmpeg",
        "-i", str(video_path),
        "-vn",
        "-acodec", "aac",
        "-b:a", "192k",
        "-ar", "44100",
        "-ac", "2",
        "-y",
        str(output_path),
    ]

    logger.info(f"Extraindo M4A AAC 192k: {output_path.name}")
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        logger.error(f"ffmpeg M4A falhou:\n{result.stderr[-1000:]}")
        return False

    size_mb = output_path.stat().st_size / (1024 * 1024)
    logger.info(f"M4A extraído: {output_path.name} ({size_mb:.2f}MB)")
    return True


def update_manifest_stage(video_name: str, stage: str, status: str, extra: dict = None):
    """Atualiza status de uma etapa no manifest."""
    if not MANIFEST_PATH.exists():
        return
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        manifest = json.load(f)

    videos = manifest.get("videos", {})
    if video_name in videos:
        if "pipeline" not in videos[video_name]:
            videos[video_name]["pipeline"] = {}
        videos[video_name]["pipeline"][stage] = status
        if extra:
            videos[video_name].update(extra)
        manifest["updatedAt"] = datetime.now(timezone.utc).isoformat()

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description="Extrai áudio de vídeos")
    parser.add_argument("--video", required=True, help="Caminho para o vídeo (ex: raw/video.mp4)")
    parser.add_argument(
        "--format",
        choices=["wav", "m4a", "both"],
        default="both",
        help="Formato de saída (padrão: both)",
    )
    args = parser.parse_args()

    video_path = PROJECT_ROOT / args.video if not os.path.isabs(args.video) else Path(args.video)
    video_name = video_path.stem
    video_filename = video_path.name

    if not video_path.exists():
        print(f"ERRO: Arquivo não encontrado: {video_path}", file=sys.stderr)
        sys.exit(1)

    logger = setup_logging(video_name)
    logger.info("=" * 60)
    logger.info(f"Extraindo áudio de: {video_path.name}")
    logger.info("=" * 60)

    AUDIO_DIR.mkdir(exist_ok=True)

    wav_path = AUDIO_DIR / f"{video_name}.wav"
    m4a_path = AUDIO_DIR / f"{video_name}.m4a"

    wav_ok = True
    m4a_ok = True

    if args.format in ("wav", "both"):
        wav_ok = extract_wav(video_path, wav_path, logger)

    if args.format in ("m4a", "both"):
        m4a_ok = extract_m4a(video_path, m4a_path, logger)

    success = wav_ok and m4a_ok

    # Atualizar manifest
    extra = {}
    if args.format in ("wav", "both") and wav_ok:
        extra["audioWavPath"] = str(wav_path.relative_to(PROJECT_ROOT))
    if args.format in ("m4a", "both") and m4a_ok:
        extra["audioM4aPath"] = str(m4a_path.relative_to(PROJECT_ROOT))
    extra["audioExtractedAt"] = datetime.now(timezone.utc).isoformat()

    update_manifest_stage(
        video_filename,
        "extractAudio",
        "done" if success else "error",
        extra,
    )

    if success:
        logger.info("Extração de áudio concluída com sucesso.")
    else:
        logger.error("Extração de áudio falhou em um ou mais formatos.")
        sys.exit(1)


if __name__ == "__main__":
    main()
