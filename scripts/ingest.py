#!/usr/bin/env python3
"""
ingest.py
─────────
Etapa 1 do pipeline: detecta e registra novos vídeos em raw/.

- Varre a pasta raw/ em busca de arquivos de vídeo suportados
- Valida formato e tamanho mínimo
- Chama get-metadata.py para extrair metadata técnica
- Atualiza manifest.json com status "ingested"
- Gera log em logs/ingest_{timestamp}.log

Uso:
  python scripts/ingest.py
  python scripts/ingest.py --video raw/meu_video.mp4
  python scripts/ingest.py --watch   (modo contínuo, verifica a cada 10s)
"""

import argparse
import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
RAW_DIR = PROJECT_ROOT / "raw"
LOGS_DIR = PROJECT_ROOT / "logs"
MANIFEST_PATH = PROJECT_ROOT / "manifest.json"

SUPPORTED_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
MIN_FILE_SIZE_MB = 0.1  # Mínimo 100KB para ignorar arquivos corrompidos


def setup_logging() -> logging.Logger:
    """Configura logging para arquivo e stdout."""
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"ingest_{timestamp}.log"

    logger = logging.getLogger("ingest")
    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    # Console handler
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # File handler
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def load_manifest() -> dict:
    """Carrega manifest.json ou retorna estrutura vazia."""
    if MANIFEST_PATH.exists():
        with open(MANIFEST_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {"videos": {}, "createdAt": datetime.now(timezone.utc).isoformat()}


def save_manifest(manifest: dict):
    """Salva manifest.json."""
    manifest["updatedAt"] = datetime.now(timezone.utc).isoformat()
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


def is_already_ingested(manifest: dict, filename: str) -> bool:
    """Verifica se o vídeo já foi ingestado."""
    videos = manifest.get("videos", {})
    return filename in videos and videos[filename].get("status") != "error"


def validate_video_file(path: Path) -> tuple[bool, str]:
    """
    Valida se o arquivo é um vídeo válido.
    Retorna (is_valid, reason).
    """
    if not path.exists():
        return False, "Arquivo não existe"

    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return False, f"Extensão não suportada: {path.suffix}"

    size_mb = path.stat().st_size / (1024 * 1024)
    if size_mb < MIN_FILE_SIZE_MB:
        return False, f"Arquivo muito pequeno: {size_mb:.2f}MB"

    return True, "OK"


def run_metadata_extraction(video_path: Path, logger: logging.Logger) -> bool:
    """
    Chama get-metadata.py para extrair metadata do vídeo.
    Retorna True se bem-sucedido.
    """
    script = PROJECT_ROOT / "scripts" / "get-metadata.py"
    cmd = [
        sys.executable,
        str(script),
        "--video", str(video_path.relative_to(PROJECT_ROOT)),
        "--output", "manifest.json",
    ]

    logger.info(f"Extraindo metadata: {video_path.name}")
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(PROJECT_ROOT))

    if result.returncode != 0:
        logger.error(f"Falha ao extrair metadata: {result.stderr}")
        return False

    logger.info(f"Metadata extraída com sucesso: {video_path.name}")
    if result.stdout:
        for line in result.stdout.strip().split("\n"):
            logger.debug(f"  {line}")
    return True


def ingest_video(video_path: Path, manifest: dict, logger: logging.Logger) -> bool:
    """
    Ingesta um vídeo: valida, extrai metadata, atualiza status.
    Retorna True se bem-sucedido.
    """
    filename = video_path.name

    # Validação
    is_valid, reason = validate_video_file(video_path)
    if not is_valid:
        logger.warning(f"Ignorando {filename}: {reason}")
        return False

    logger.info(f"Ingestando: {filename}")

    # Extração de metadata
    success = run_metadata_extraction(video_path, logger)

    # Recarregar manifest (foi atualizado por get-metadata.py)
    updated_manifest = load_manifest()

    if filename in updated_manifest.get("videos", {}):
        updated_manifest["videos"][filename]["status"] = "ingested" if success else "error"
        updated_manifest["videos"][filename]["ingestedAt"] = datetime.now(timezone.utc).isoformat()
        # Pipeline stages tracking
        updated_manifest["videos"][filename]["pipeline"] = {
            "ingest": "done" if success else "error",
            "extractAudio": "pending",
            "transcribe": "pending",
            "analyze": "pending",
            "generateEdl": "pending",
            "processVideo": "pending",
            "remotionRender": "pending",
            "qualityControl": "pending",
            "generateMetadata": "pending",
        }
        save_manifest(updated_manifest)

    return success


def scan_raw_dir(force: bool = False) -> list[Path]:
    """
    Varre raw/ em busca de vídeos não-ingestados.
    Se force=True, reingestar todos.
    """
    if not RAW_DIR.exists():
        RAW_DIR.mkdir(parents=True)
        return []

    manifest = load_manifest()
    videos = []

    for f in sorted(RAW_DIR.iterdir()):
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS:
            if force or not is_already_ingested(manifest, f.name):
                videos.append(f)

    return videos


def main():
    parser = argparse.ArgumentParser(description="Ingesta vídeos em raw/")
    parser.add_argument("--video", help="Ingestar apenas este vídeo específico")
    parser.add_argument("--force", action="store_true", help="Reingestar mesmo se já processado")
    parser.add_argument("--watch", action="store_true", help="Modo contínuo (verifica a cada 10s)")
    args = parser.parse_args()

    logger = setup_logging()
    logger.info("=" * 60)
    logger.info("AI Video Editor — Ingest")
    logger.info("=" * 60)

    def run_once():
        if args.video:
            video_path = PROJECT_ROOT / args.video if not os.path.isabs(args.video) else Path(args.video)
            videos = [video_path]
        else:
            videos = scan_raw_dir(force=args.force)

        if not videos:
            logger.info("Nenhum vídeo novo encontrado em raw/")
            return 0

        logger.info(f"Encontrados {len(videos)} vídeo(s) para ingestar")
        success_count = 0

        for video_path in videos:
            manifest = load_manifest()
            if ingest_video(video_path, manifest, logger):
                success_count += 1
            else:
                logger.error(f"Falha ao ingestar: {video_path.name}")

        logger.info(f"Ingest concluído: {success_count}/{len(videos)} com sucesso")
        return success_count

    if args.watch:
        logger.info("Modo watch ativado. Verificando a cada 10 segundos...")
        while True:
            run_once()
            time.sleep(10)
    else:
        count = run_once()
        sys.exit(0 if count >= 0 else 1)


if __name__ == "__main__":
    main()
