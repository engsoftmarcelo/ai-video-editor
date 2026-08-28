#!/usr/bin/env python3
"""
quality-control.py
──────────────────
Etapa 11 do pipeline: controle de qualidade automatizado com Gemini.

- Extrai frames do vídeo final via FFmpeg
- Analisa níveis de áudio
- Envia frames + metadata para Gemini 2.5 Pro
- Verifica: safe zones, legendas, enquadramento, áudio, ritmo
- Gera relatório em logs/{name}_qc.json

Uso:
  python scripts/quality-control.py --video raw/video.mp4
  python scripts/quality-control.py --video raw/video.mp4 --render renders/tiktok/video.mp4
"""

import argparse
import json
import logging
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
RENDERS_DIR = PROJECT_ROOT / "renders"
INTERMEDIATE_DIR = PROJECT_ROOT / "intermediate"
LOGS_DIR = PROJECT_ROOT / "logs"
MANIFEST_PATH = PROJECT_ROOT / "manifest.json"
PROMPTS_DIR = PROJECT_ROOT / "config" / "prompts"

try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_QC_MODEL", "gemini-2.5-pro")


def setup_logging(video_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"qc_{video_name}_{timestamp}.log"

    logger = logging.getLogger(f"qc.{video_name}")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def extract_frames(video_path: Path, output_dir: Path, fps: float, logger: logging.Logger) -> list[Path]:
    """
    Extrai frames do vídeo para análise visual.
    fps=1 = 1 frame por segundo.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    pattern = output_dir / "frame_%04d.jpg"

    cmd = [
        "ffmpeg",
        "-i", str(video_path),
        "-vf", f"fps={fps},scale=540:960",  # Metade da resolução para economizar
        "-q:v", "5",                          # Qualidade JPEG boa
        "-y",
        str(pattern),
    ]

    logger.info(f"Extraindo frames ({fps} fps)...")
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        logger.error(f"Extração de frames falhou:\n{result.stderr[-500:]}")
        return []

    frames = sorted(output_dir.glob("frame_*.jpg"))
    logger.info(f"Frames extraídos: {len(frames)}")
    return frames


def get_audio_stats(video_path: Path, logger: logging.Logger) -> dict:
    """
    Analisa níveis de áudio via FFmpeg volumedetect.
    """
    cmd = [
        "ffmpeg",
        "-i", str(video_path),
        "-af", "volumedetect",
        "-f", "null",
        "-",
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    stderr = result.stderr

    stats = {}
    import re
    for line in stderr.split("\n"):
        if "mean_volume" in line:
            m = re.search(r"mean_volume: ([-\d.]+) dB", line)
            if m:
                stats["meanVolumeDb"] = float(m.group(1))
        elif "max_volume" in line:
            m = re.search(r"max_volume: ([-\d.]+) dB", line)
            if m:
                stats["maxVolumeDb"] = float(m.group(1))

    logger.info(f"Stats de áudio: {stats}")
    return stats


def get_video_duration(path: Path) -> float:
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    data = json.loads(result.stdout)
    return float(data.get("format", {}).get("duration", 0))


def run_gemini_qc(
    video_path: Path,
    frames: list[Path],
    audio_stats: dict,
    duration: float,
    logger: logging.Logger,
) -> dict:
    """
    Envia frames e metadata para Gemini para análise de QC.
    """
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY não configurada.")

    try:
        import google.generativeai as genai
    except ImportError:
        raise ImportError("Execute: pip install google-genai")

    genai.configure(api_key=GEMINI_API_KEY)

    # Selecionar frames representativos (máximo 10 para economizar tokens)
    selected_frames = frames
    if len(frames) > 10:
        step = len(frames) // 10
        selected_frames = frames[::step][:10]

    logger.info(f"Analisando {len(selected_frames)} frames com Gemini QC...")

    # Fazer upload do vídeo (mais eficiente que frames individuais)
    logger.info("Fazendo upload do vídeo para QC...")
    video_file = genai.upload_file(str(video_path), mime_type="video/mp4")

    import time
    while video_file.state.name == "PROCESSING":
        time.sleep(5)
        video_file = genai.get_file(video_file.name)

    base_prompt = ""
    prompt_path = PROMPTS_DIR / "quality-control.md"
    if prompt_path.exists():
        with open(prompt_path, encoding="utf-8") as f:
            base_prompt = f.read()

    prompt = f"""{base_prompt}

## Vídeo em análise

- **Resolução esperada:** 1080×1920 (9:16)
- **Duração:** {duration:.1f}s
- **Stats de áudio:** {json.dumps(audio_stats)}

## Safe zones para verificação

- **TikTok:** Evitar conteúdo importante no top 150px, bottom 320px, left 60px, right 120px
- **Instagram Reels:** Evitar no top 210px, bottom 310px
- **YouTube Shorts:** Evitar no top/bottom 285px

## Sua tarefa

Analise este vídeo e retorne um JSON de controle de qualidade:

{{
  "passed": true,
  "overallScore": 8.5,
  "issues": [
    {{
      "severity": "error|warning|info",
      "category": "safe_zone|text|audio|framing|pacing|caption|technical",
      "description": "Descrição clara do problema",
      "timestampSec": 5.0,
      "suggestion": "Como corrigir"
    }}
  ],
  "checks": {{
    "safeZones": {{"passed": true, "notes": ""}},
    "textLegibility": {{"passed": true, "notes": ""}},
    "framing": {{"passed": true, "notes": ""}},
    "audioLevels": {{"passed": true, "notes": ""}},
    "pacing": {{"passed": true, "notes": ""}},
    "captionSync": {{"passed": true, "notes": ""}},
    "hookStrength": {{"passed": true, "notes": ""}}
  }},
  "recommendations": ["sugestão 1", "sugestão 2"]
}}

Regras:
- "error" = problema grave que deve ser corrigido antes do upload
- "warning" = problema moderado que impacta qualidade
- "info" = sugestão de melhoria
- Áudio com meanVolume < -30dB = muito baixo (warning)
- Áudio com maxVolume > -0.5dB = possível clipping (error)
- Retorne APENAS o JSON
"""

    model = genai.GenerativeModel(
        GEMINI_MODEL,
        generation_config={"response_mime_type": "application/json"},
    )

    response = model.generate_content([video_file, prompt])

    video_file.delete()
    logger.info("Arquivo removido da Gemini API")

    return json.loads(response.text)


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
    parser = argparse.ArgumentParser(description="Controle de qualidade do vídeo finalizado")
    parser.add_argument("--video", required=True, help="Caminho do vídeo original (ex: raw/video.mp4)")
    parser.add_argument("--render", help="Caminho do vídeo renderizado para QC (padrão: intermediate/{name}_base.mp4)")
    args = parser.parse_args()

    video_path = PROJECT_ROOT / args.video if not os.path.isabs(args.video) else Path(args.video)
    video_name = video_path.stem
    video_filename = video_path.name

    # Vídeo para analisar (render final ou base processado)
    if args.render:
        render_path = Path(args.render)
    else:
        render_path = INTERMEDIATE_DIR / f"{video_name}_base.mp4"
        if not render_path.exists():
            # Tentar render TikTok
            render_path = RENDERS_DIR / "tiktok" / f"{video_name}.mp4"

    if not render_path.exists():
        print(f"ERRO: Vídeo para QC não encontrado: {render_path}", file=sys.stderr)
        sys.exit(1)

    logger = setup_logging(video_name)
    logger.info("=" * 60)
    logger.info(f"QC: {render_path.name}")
    logger.info("=" * 60)

    try:
        # Extrair frames para análise
        with tempfile.TemporaryDirectory() as tmp_dir:
            frames_dir = Path(tmp_dir) / "frames"
            frames = extract_frames(render_path, frames_dir, fps=0.5, logger=logger)

            # Stats de áudio
            audio_stats = get_audio_stats(render_path, logger)

            # Duração
            duration = get_video_duration(render_path)

            # QC com Gemini
            qc_report = run_gemini_qc(render_path, frames, audio_stats, duration, logger)

        # Enriquecer relatório
        qc_report["createdAt"] = datetime.now(timezone.utc).isoformat()
        qc_report["videoFile"] = str(render_path)
        qc_report["audioStats"] = audio_stats
        qc_report["durationSec"] = duration
        qc_report["model"] = GEMINI_MODEL

        # Salvar relatório
        qc_path = LOGS_DIR / f"{video_name}_qc.json"
        with open(qc_path, "w", encoding="utf-8") as f:
            json.dump(qc_report, f, indent=2, ensure_ascii=False)

        passed = qc_report.get("passed", False)
        score = qc_report.get("overallScore", 0)
        issues = qc_report.get("issues", [])
        errors = [i for i in issues if i.get("severity") == "error"]
        warnings = [i for i in issues if i.get("severity") == "warning"]

        logger.info("=" * 60)
        logger.info(f"QC resultado: {'PASSOU' if passed else 'FALHOU'}")
        logger.info(f"Score: {score}/10")
        logger.info(f"Erros: {len(errors)} | Avisos: {len(warnings)}")
        if errors:
            for err in errors:
                logger.error(f"  [ERRO] {err.get('description')}")
        if warnings:
            for warn in warnings:
                logger.warning(f"  [AVISO] {warn.get('description')}")
        logger.info(f"Relatório: {qc_path}")
        logger.info("=" * 60)

        update_manifest_stage(
            video_filename, "qualityControl",
            "done" if passed else "failed",
            {
                "qcPath": str(qc_path.relative_to(PROJECT_ROOT)),
                "qcScore": score,
                "qcPassed": passed,
                "qcErrors": len(errors),
            }
        )

        # Exit code não-zero se QC falhou por erros graves
        if errors:
            sys.exit(2)  # Código 2 = QC falhou, não erro de script

    except Exception as e:
        logger.error(f"QC falhou: {e}", exc_info=True)
        update_manifest_stage(video_filename, "qualityControl", "error")
        sys.exit(1)


if __name__ == "__main__":
    main()
