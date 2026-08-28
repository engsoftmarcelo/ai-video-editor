#!/usr/bin/env python3
"""
run-pipeline.py
───────────────
Orquestrador principal do pipeline de edição de vídeo.

Executa todas as etapas em sequência:
  1. ingest        → detecta e registra o vídeo
  2. metadata      → extrai metadata técnica
  3. extract-audio → extrai WAV e M4A
  4. transcribe    → transcreve áudio
  5. analyze       → analisa conteúdo com Gemini
  6. generate-edl  → gera EDL JSON
  7. process-video → executa FFmpeg (cortes, resize, áudio)
  8. qc            → controle de qualidade
  9. gen-metadata  → gera título, descrição, hashtags

Uso:
  python scripts/run-pipeline.py --video raw/video.mp4
  python scripts/run-pipeline.py --video raw/video.mp4 --steps ingest,metadata,extract-audio
  python scripts/run-pipeline.py --video raw/video.mp4 --from-step transcribe
  python scripts/run-pipeline.py --video raw/video.mp4 --skip qc
  python scripts/run-pipeline.py --video raw/video.mp4 --style vlog --provider gemini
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
LOGS_DIR = PROJECT_ROOT / "logs"
MANIFEST_PATH = PROJECT_ROOT / "manifest.json"

# Definição das etapas do pipeline (nome, script, args_extras)
PIPELINE_STEPS = [
    "ingest",
    "metadata",
    "extract-audio",
    "transcribe",
    "analyze",
    "generate-edl",
    "process-video",
    "qc",
    "gen-metadata",
]

STEP_SCRIPTS = {
    "ingest": ("scripts/ingest.py", []),
    "metadata": ("scripts/get-metadata.py", []),
    "extract-audio": ("scripts/extract-audio.py", []),
    "transcribe": ("scripts/transcribe.py", []),
    "analyze": ("scripts/analyze.py", []),
    "generate-edl": ("scripts/generate-edl.py", []),
    "process-video": ("scripts/process-video.py", []),
    "qc": ("scripts/quality-control.py", []),
    "gen-metadata": ("scripts/generate-metadata.py", []),
}


def setup_logging(video_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"pipeline_{video_name}_{timestamp}.log"

    logger = logging.getLogger(f"pipeline.{video_name}")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def run_step(
    step: str,
    video_arg: str,
    extra_args: list,
    logger: logging.Logger,
) -> tuple[bool, float]:
    """
    Executa uma etapa do pipeline como subprocesso.
    Retorna (success, elapsed_seconds).
    """
    script_rel, _ = STEP_SCRIPTS[step]
    script_path = PROJECT_ROOT / script_rel

    if not script_path.exists():
        logger.error(f"Script não encontrado: {script_path}")
        return False, 0.0

    cmd = [sys.executable, str(script_path), "--video", video_arg] + extra_args

    logger.info(f"▶ Executando etapa: {step}")
    logger.debug(f"  Comando: {' '.join(cmd)}")

    start = time.time()
    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        text=True,
    )
    elapsed = time.time() - start

    if result.returncode == 0:
        logger.info(f"✓ {step} — concluído em {elapsed:.1f}s")
        return True, elapsed
    elif result.returncode == 2:
        # Código 2 = QC falhou por problemas no vídeo (não erro do script)
        logger.warning(f"⚠ {step} — QC detectou problemas (exitcode=2) — {elapsed:.1f}s")
        return True, elapsed  # Não bloquear pipeline por QC warnings
    else:
        logger.error(f"✗ {step} — falhou (exitcode={result.returncode}) — {elapsed:.1f}s")
        return False, elapsed


def get_steps_to_run(args) -> list[str]:
    """Determina quais etapas executar baseado nos args."""
    if args.steps:
        requested = [s.strip() for s in args.steps.split(",")]
        invalid = [s for s in requested if s not in PIPELINE_STEPS]
        if invalid:
            print(f"Etapas inválidas: {invalid}")
            print(f"Etapas disponíveis: {PIPELINE_STEPS}")
            sys.exit(1)
        return requested

    steps = list(PIPELINE_STEPS)

    if args.from_step:
        if args.from_step not in PIPELINE_STEPS:
            print(f"Etapa inválida: {args.from_step}")
            sys.exit(1)
        idx = PIPELINE_STEPS.index(args.from_step)
        steps = PIPELINE_STEPS[idx:]

    if args.skip:
        skip_list = [s.strip() for s in args.skip.split(",")]
        steps = [s for s in steps if s not in skip_list]

    return steps


def build_extra_args(step: str, args) -> list[str]:
    """Constrói args extras para cada etapa."""
    extra = []

    if step == "transcribe":
        if args.provider:
            extra += ["--provider", args.provider]
        if args.model:
            extra += ["--model", args.model]

    if step == "generate-edl":
        if args.style:
            extra += ["--style", args.style]

    if step == "gen-metadata":
        extra += ["--platform", "all"]

    return extra


def print_summary(results: dict, total_elapsed: float, logger: logging.Logger):
    """Imprime resumo do pipeline."""
    logger.info("")
    logger.info("=" * 60)
    logger.info("RESUMO DO PIPELINE")
    logger.info("=" * 60)

    for step, (success, elapsed) in results.items():
        status = "✓" if success else "✗"
        logger.info(f"  {status} {step:<20} {elapsed:>6.1f}s")

    logger.info("-" * 60)
    logger.info(f"  Total: {total_elapsed:.1f}s")

    failed = [s for s, (ok, _) in results.items() if not ok]
    if failed:
        logger.error(f"  Etapas com falha: {failed}")
    else:
        logger.info("  Todas as etapas concluídas com sucesso!")
    logger.info("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Pipeline de edição de vídeo AI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python scripts/run-pipeline.py --video raw/meu_video.mp4
  python scripts/run-pipeline.py --video raw/meu_video.mp4 --steps ingest,metadata
  python scripts/run-pipeline.py --video raw/meu_video.mp4 --from-step transcribe
  python scripts/run-pipeline.py --video raw/meu_video.mp4 --skip qc,gen-metadata
  python scripts/run-pipeline.py --video raw/meu_video.mp4 --provider gemini --style vlog
        """,
    )
    parser.add_argument("--video", required=True, help="Caminho para o vídeo (ex: raw/video.mp4)")
    parser.add_argument("--steps", help="Etapas específicas (separadas por vírgula)")
    parser.add_argument("--from-step", help="Iniciar a partir desta etapa")
    parser.add_argument("--skip", help="Pular estas etapas (separadas por vírgula)")
    parser.add_argument("--provider", choices=["whisper", "gemini"], help="Provedor de transcrição")
    parser.add_argument("--model", help="Modelo Whisper (tiny, base, small, medium, large)")
    parser.add_argument("--style", help="Estilo de edição (educational, vlog, entertainment)")
    parser.add_argument("--no-fail-fast", action="store_true", help="Continuar mesmo com erros")
    args = parser.parse_args()

    video_arg = args.video
    video_path = PROJECT_ROOT / video_arg if not os.path.isabs(video_arg) else Path(video_arg)
    video_name = video_path.stem

    logger = setup_logging(video_name)
    steps = get_steps_to_run(args)

    logger.info("=" * 60)
    logger.info("AI VIDEO EDITOR — PIPELINE")
    logger.info(f"Vídeo: {video_arg}")
    logger.info(f"Etapas: {' → '.join(steps)}")
    logger.info(f"Iniciado: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    results = {}
    total_start = time.time()
    failed = False

    for step in steps:
        extra_args = build_extra_args(step, args)
        success, elapsed = run_step(step, video_arg, extra_args, logger)
        results[step] = (success, elapsed)

        if not success and not args.no_fail_fast:
            logger.error(f"Pipeline interrompido na etapa: {step}")
            failed = True
            break

    total_elapsed = time.time() - total_start
    print_summary(results, total_elapsed, logger)

    # Atualizar status geral no manifest
    if MANIFEST_PATH.exists():
        with open(MANIFEST_PATH, encoding="utf-8") as f:
            manifest = json.load(f)
        videos = manifest.get("videos", {})
        vf = video_path.name
        if vf in videos:
            videos[vf]["pipelineStatus"] = "completed" if not failed else "failed"
            videos[vf]["pipelineCompletedAt"] = datetime.now(timezone.utc).isoformat()
        manifest["updatedAt"] = datetime.now(timezone.utc).isoformat()
        with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
