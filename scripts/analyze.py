#!/usr/bin/env python3
"""
analyze.py
──────────
Etapa 5 do pipeline: análise de conteúdo com Gemini.

- Detecta silêncios via FFmpeg silencedetect
- Envia vídeo + transcrição para Gemini 2.5 Pro
- Pontua cada segmento: hook, valor, humor, erro, filler
- Detecta highlights (trechos com maior potencial viral)
- Salva análise em analysis/{name}.json

Uso:
  python scripts/analyze.py --video raw/video.mp4
"""

import argparse
import json
import logging
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
ANALYSIS_DIR = PROJECT_ROOT / "analysis"
TRANSCRIPTS_DIR = PROJECT_ROOT / "transcripts"
LOGS_DIR = PROJECT_ROOT / "logs"
MANIFEST_PATH = PROJECT_ROOT / "manifest.json"
PROMPTS_DIR = PROJECT_ROOT / "config" / "prompts"

try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_ANALYSIS_MODEL", "gemini-2.5-pro")


def setup_logging(video_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"analyze_{video_name}_{timestamp}.log"

    logger = logging.getLogger(f"analyze.{video_name}")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def detect_silences(video_path: Path, logger: logging.Logger) -> list:
    """
    Usa FFmpeg silencedetect para encontrar silêncios no vídeo.
    Retorna lista de {startSec, endSec, durationSec}.
    """
    cmd = [
        "ffmpeg",
        "-i", str(video_path),
        "-af", "silencedetect=n=-40dB:d=0.5",
        "-f", "null",
        "-",
    ]

    logger.info("Detectando silêncios com FFmpeg...")
    result = subprocess.run(cmd, capture_output=True, text=True)
    # silencedetect escreve no stderr
    output = result.stderr

    silences = []
    current_start = None

    for line in output.split("\n"):
        start_match = re.search(r"silence_start: ([\d.]+)", line)
        end_match = re.search(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", line)

        if start_match:
            current_start = float(start_match.group(1))
        elif end_match and current_start is not None:
            end = float(end_match.group(1))
            duration = float(end_match.group(2))
            silences.append({
                "startSec": current_start,
                "endSec": end,
                "durationSec": duration,
            })
            current_start = None

    logger.info(f"Silêncios detectados: {len(silences)}")
    return silences


def load_transcript(transcript_path: Path) -> dict:
    with open(transcript_path, encoding="utf-8") as f:
        return json.load(f)


def load_prompt(prompt_name: str) -> str:
    """Carrega prompt do arquivo config/prompts/{name}.md"""
    prompt_path = PROMPTS_DIR / f"{prompt_name}.md"
    if prompt_path.exists():
        with open(prompt_path, encoding="utf-8") as f:
            return f.read()
    return ""


def analyze_with_gemini(
    video_path: Path,
    transcript: dict,
    silences: list,
    logger: logging.Logger,
) -> dict:
    """
    Usa Gemini 2.5 Pro para analisar vídeo + transcrição.
    Retorna JSON de análise estruturada.
    """
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY não configurada.")

    try:
        import google.generativeai as genai
    except ImportError:
        raise ImportError("Execute: pip install google-genai")

    genai.configure(api_key=GEMINI_API_KEY)

    # Fazer upload do vídeo
    logger.info(f"Fazendo upload do vídeo: {video_path.name}")
    video_file = genai.upload_file(str(video_path), mime_type="video/mp4")

    # Aguardar processamento do vídeo
    import time
    logger.info("Aguardando processamento do vídeo pela API...")
    while video_file.state.name == "PROCESSING":
        time.sleep(5)
        video_file = genai.get_file(video_file.name)

    if video_file.state.name == "FAILED":
        raise RuntimeError("Processamento do vídeo falhou na Gemini API")

    logger.info("Vídeo processado com sucesso")

    # Preparar contexto de transcrição (resumido para economizar tokens)
    full_text = transcript.get("fullText", "")
    duration_sec = transcript.get("durationMs", 0) / 1000

    # Carregar prompt base
    base_prompt = load_prompt("analyze")
    if not base_prompt:
        # Prompt inline de fallback
        base_prompt = """Você é um editor profissional de vídeos para TikTok, Instagram Reels e YouTube Shorts."""

    prompt = f"""{base_prompt}

## Dados do vídeo

**Duração total:** {duration_sec:.1f} segundos
**Transcrição completa:**
{full_text}

**Silêncios detectados pelo FFmpeg:**
{json.dumps(silences, indent=2)}

## Sua tarefa

Analise o vídeo e a transcrição. Retorne um JSON válido com esta estrutura exata:

{{
  "contentType": "educational|vlog|tutorial|interview|entertainment",
  "idealDurationSec": 45,
  "hookText": "frase mais forte para usar como hook nos primeiros 3 segundos",
  "hookScore": 8.5,
  "viralScore": 7.0,
  "speakers": ["SPEAKER_00"],
  "segments": [
    {{
      "startSec": 0.0,
      "endSec": 5.0,
      "text": "texto do segmento",
      "type": "hook|value|humor|cta|filler|error|repetition|silence|transition",
      "score": 8.0,
      "hookScore": 9.0,
      "viralScore": 7.5,
      "reason": "Por que este segmento foi classificado assim",
      "shouldCut": false,
      "suggestZoom": true
    }}
  ],
  "suggestedTitle": "Título sugerido para o vídeo",
  "suggestedCta": "Texto de call-to-action",
  "editorNotes": "Notas gerais para o editor"
}}

Regras:
- Scores vão de 0 a 10
- Marque shouldCut: true para fillers, erros, repetições e silêncios longos (>1.5s)
- Marque suggestZoom: true nos momentos mais impactantes e no hook
- hookScore alto = frase que gera curiosidade ou surpresa nos primeiros 3s
- viralScore alto = potencial de compartilhamento, emoção ou informação valiosa
- Retorne APENAS o JSON, sem texto adicional
"""

    model = genai.GenerativeModel(
        GEMINI_MODEL,
        generation_config={"response_mime_type": "application/json"},
    )

    logger.info(f"Analisando conteúdo com {GEMINI_MODEL}...")
    response = model.generate_content([video_file, prompt])
    logger.info("Análise concluída")

    # Limpar arquivo da API
    video_file.delete()
    logger.info("Arquivo de vídeo removido da Gemini API")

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
    parser = argparse.ArgumentParser(description="Analisa conteúdo do vídeo com Gemini")
    parser.add_argument("--video", required=True, help="Caminho para o vídeo (ex: raw/video.mp4)")
    args = parser.parse_args()

    video_path = PROJECT_ROOT / args.video if not os.path.isabs(args.video) else Path(args.video)
    video_name = video_path.stem
    video_filename = video_path.name

    logger = setup_logging(video_name)
    logger.info("=" * 60)
    logger.info(f"Analisando: {video_path.name}")
    logger.info("=" * 60)

    ANALYSIS_DIR.mkdir(exist_ok=True)

    # Carregar transcrição
    transcript_path = TRANSCRIPTS_DIR / f"{video_name}.json"
    if not transcript_path.exists():
        logger.error(f"Transcrição não encontrada: {transcript_path}")
        logger.error("Execute primeiro: python scripts/transcribe.py --video ...")
        sys.exit(1)

    transcript = load_transcript(transcript_path)
    logger.info(f"Transcrição carregada: {len(transcript.get('words', []))} palavras")

    # Detectar silêncios
    silences = detect_silences(video_path, logger)

    try:
        analysis = analyze_with_gemini(video_path, transcript, silences, logger)

        # Enriquecer com metadata
        analysis["createdAt"] = datetime.now(timezone.utc).isoformat()
        analysis["videoFile"] = str(video_path.relative_to(PROJECT_ROOT))
        analysis["model"] = GEMINI_MODEL
        analysis["silences"] = silences

        # Salvar
        output_path = ANALYSIS_DIR / f"{video_name}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(analysis, f, indent=2, ensure_ascii=False)

        logger.info(f"Análise salva: {output_path}")
        logger.info(f"Tipo de conteúdo: {analysis.get('contentType')}")
        logger.info(f"Hook score: {analysis.get('hookScore')}/10")
        logger.info(f"Viral score: {analysis.get('viralScore')}/10")
        logger.info(f"Duração ideal: {analysis.get('idealDurationSec')}s")
        logger.info(f"Segmentos analisados: {len(analysis.get('segments', []))}")

        update_manifest_stage(
            video_filename, "analyze", "done",
            {"analysisPath": str(output_path.relative_to(PROJECT_ROOT))}
        )

    except Exception as e:
        logger.error(f"Análise falhou: {e}", exc_info=True)
        update_manifest_stage(video_filename, "analyze", "error")
        sys.exit(1)


if __name__ == "__main__":
    main()
