#!/usr/bin/env python3
"""
generate-edl.py
───────────────
Etapa 7 do pipeline: gera o EDL JSON completo com Gemini.

- Carrega análise + transcrição + metadata do vídeo
- Envia contexto para Gemini 2.5 Pro com schema JSON estrito
- Valida o EDL gerado contra o schema esperado
- Salva em edits/{name}.json

Uso:
  python scripts/generate-edl.py --video raw/video.mp4
  python scripts/generate-edl.py --video raw/video.mp4 --style "educational"
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
ANALYSIS_DIR = PROJECT_ROOT / "analysis"
TRANSCRIPTS_DIR = PROJECT_ROOT / "transcripts"
EDITS_DIR = PROJECT_ROOT / "edits"
LOGS_DIR = PROJECT_ROOT / "logs"
MANIFEST_PATH = PROJECT_ROOT / "manifest.json"
PROMPTS_DIR = PROJECT_ROOT / "config" / "prompts"

try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_EDL_MODEL", "gemini-2.5-pro")


def setup_logging(video_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"generate_edl_{video_name}_{timestamp}.log"

    logger = logging.getLogger(f"generate-edl.{video_name}")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_prompt(prompt_name: str) -> str:
    prompt_path = PROMPTS_DIR / f"{prompt_name}.md"
    if prompt_path.exists():
        with open(prompt_path, encoding="utf-8") as f:
            return f.read()
    return ""


def validate_edl(edl: dict) -> tuple[bool, list[str]]:
    """
    Validação básica do EDL gerado.
    Retorna (is_valid, list_of_errors).
    """
    errors = []

    # Campos obrigatórios
    required = ["video", "format", "cuts", "durationSeconds"]
    for field in required:
        if field not in edl:
            errors.append(f"Campo obrigatório ausente: {field}")

    # format deve ser 9:16
    if edl.get("format") != "9:16":
        errors.append(f"format deve ser '9:16', recebido: {edl.get('format')}")

    # cuts deve ter pelo menos 1 item
    cuts = edl.get("cuts", [])
    if not cuts:
        errors.append("cuts está vazio — necessário pelo menos 1 segmento")

    # Validar cada cut
    for i, cut in enumerate(cuts):
        if "start" not in cut or "end" not in cut:
            errors.append(f"cuts[{i}]: campos 'start' e 'end' são obrigatórios")
        elif cut["start"] >= cut["end"]:
            errors.append(f"cuts[{i}]: start ({cut['start']}) deve ser menor que end ({cut['end']})")

    # durationSeconds deve ser positivo
    dur = edl.get("durationSeconds", 0)
    if dur <= 0:
        errors.append(f"durationSeconds deve ser positivo: {dur}")

    # Verificar sobreposição de cuts
    sorted_cuts = sorted(cuts, key=lambda c: c.get("start", 0))
    for i in range(1, len(sorted_cuts)):
        prev_end = sorted_cuts[i - 1].get("end", 0)
        curr_start = sorted_cuts[i].get("start", 0)
        if curr_start < prev_end:
            errors.append(
                f"Cortes sobrepostos: cuts[{i-1}].end={prev_end} > cuts[{i}].start={curr_start}"
            )

    return len(errors) == 0, errors


def generate_edl_with_gemini(
    video_path: Path,
    analysis: dict,
    transcript: dict,
    manifest_entry: dict,
    style: str,
    logger: logging.Logger,
) -> dict:
    """
    Chama Gemini 2.5 Pro para gerar o EDL completo.
    """
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY não configurada.")

    try:
        import google.generativeai as genai
    except ImportError:
        raise ImportError("Execute: pip install google-genai")

    genai.configure(api_key=GEMINI_API_KEY)

    # Resumir segments para não exceder token limit
    segments_summary = []
    for seg in analysis.get("segments", []):
        if not seg.get("shouldCut", False):
            segments_summary.append({
                "start": seg["startSec"],
                "end": seg["endSec"],
                "text": seg["text"][:100],
                "type": seg["type"],
                "hookScore": seg.get("hookScore", 0),
                "viralScore": seg.get("viralScore", 0),
                "suggestZoom": seg.get("suggestZoom", False),
            })

    base_prompt = load_prompt("generate-edl")
    video_duration = manifest_entry.get("format", {}).get("durationSec", 0)
    ideal_duration = analysis.get("idealDurationSec", 45)
    content_type = analysis.get("contentType", "educational")
    hook_text = analysis.get("hookText", "")

    prompt = f"""{base_prompt}

## Contexto do vídeo

- **Arquivo:** {video_path.name}
- **Duração original:** {video_duration:.1f}s
- **Tipo de conteúdo:** {content_type}
- **Estilo de edição:** {style}
- **Duração ideal:** {ideal_duration}s
- **Hook detectado:** "{hook_text}"
- **Hook score:** {analysis.get('hookScore', 0)}/10
- **Viral score:** {analysis.get('viralScore', 0)}/10

## Segmentos aprovados (shouldCut=false)

{json.dumps(segments_summary, indent=2, ensure_ascii=False)}

## Suas tarefa

Gere um EDL JSON profissional para transformar este vídeo em um Reel/TikTok/Short vertical de {ideal_duration}s.

O JSON deve seguir EXATAMENTE esta estrutura:

{{
  "version": "1.0",
  "video": "{str(video_path.relative_to(PROJECT_ROOT))}",
  "format": "9:16",
  "durationSeconds": {ideal_duration},
  "cuts": [
    {{"start": 2.5, "end": 18.0, "label": "hook"}}
  ],
  "zoom": [
    {{"start": 2.5, "end": 5.0, "scale": 1.2, "anchorX": 0.5, "anchorY": 0.3, "type": "punch_in"}}
  ],
  "captions": [
    {{"start": 2.5, "end": 5.0, "text": "texto da legenda", "highlightWords": ["palavra"], "style": null}}
  ],
  "broll": [],
  "music": {{"track": "none", "volumeDb": -18, "fadeInSec": 1, "fadeOutSec": 2}},
  "soundEffects": [
    {{"time": 2.5, "type": "whoosh", "volumeDb": -6}}
  ],
  "transitions": [
    {{"time": 18.0, "type": "cut", "durationSec": 0}}
  ],
  "color": {{"preset": "neutral", "brightness": 0, "contrast": 0.05, "saturation": 1.1}},
  "motionGraphics": [
    {{"start": 0, "end": 2.5, "type": "title", "text": "Título do vídeo"}}
  ],
  "export": {{"platforms": ["tiktok", "instagram", "shorts"], "fps": 30, "crf": 20, "audioBitrateKbps": 160}},
  "metadata": {{
    "title": "Título otimizado para SEO",
    "description": "Descrição com CTA clara...",
    "hashtags": ["#tag1", "#tag2"],
    "hookScore": {analysis.get('hookScore', 7)},
    "viralScore": {analysis.get('viralScore', 6)}
  }}
}}

Regras editoriais:
1. Os timestamps em 'cuts' são do VÍDEO ORIGINAL (não editado)
2. Os timestamps em 'zoom', 'captions', 'motionGraphics', 'soundEffects' são da TIMELINE EDITADA (após cortes)
3. Nunca criar cortes sobrepostos
4. Manter o hook nos primeiros 3s da timeline editada
5. Legendas devem cobrir toda a fala dos segmentos selecionados
6. Zoom apenas em momentos impactantes — máximo 2-3 por vídeo
7. SFX "whoosh" em transições de punch-in; "pop" em momentos de destaque
8. O vídeo final deve parecer editado por um editor humano profissional
9. Retorne APENAS o JSON, sem texto adicional
"""

    model = genai.GenerativeModel(
        GEMINI_MODEL,
        generation_config={"response_mime_type": "application/json"},
    )

    logger.info(f"Gerando EDL com {GEMINI_MODEL}...")
    response = model.generate_content([prompt])
    logger.info("EDL gerado")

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
    parser = argparse.ArgumentParser(description="Gera EDL JSON com Gemini")
    parser.add_argument("--video", required=True, help="Caminho para o vídeo (ex: raw/video.mp4)")
    parser.add_argument(
        "--style",
        default="educational",
        help="Estilo de edição: educational, vlog, entertainment, fast_cuts (padrão: educational)",
    )
    args = parser.parse_args()

    video_path = PROJECT_ROOT / args.video if not os.path.isabs(args.video) else Path(args.video)
    video_name = video_path.stem
    video_filename = video_path.name

    logger = setup_logging(video_name)
    logger.info("=" * 60)
    logger.info(f"Gerando EDL: {video_path.name} (estilo: {args.style})")
    logger.info("=" * 60)

    EDITS_DIR.mkdir(exist_ok=True)

    # Carregar dados
    analysis_path = ANALYSIS_DIR / f"{video_name}.json"
    if not analysis_path.exists():
        logger.error(f"Análise não encontrada: {analysis_path}")
        logger.error("Execute primeiro: python scripts/analyze.py --video ...")
        sys.exit(1)

    transcript_path = TRANSCRIPTS_DIR / f"{video_name}.json"
    if not transcript_path.exists():
        logger.error(f"Transcrição não encontrada: {transcript_path}")
        sys.exit(1)

    analysis = load_json(analysis_path)
    transcript = load_json(transcript_path)

    # Carregar manifest entry
    manifest = load_json(MANIFEST_PATH) if MANIFEST_PATH.exists() else {}
    manifest_entry = manifest.get("videos", {}).get(video_filename, {})

    try:
        edl = generate_edl_with_gemini(
            video_path, analysis, transcript, manifest_entry, args.style, logger
        )

        # Validar EDL
        is_valid, errors = validate_edl(edl)
        if not is_valid:
            logger.warning(f"EDL tem problemas de validação ({len(errors)}):")
            for err in errors:
                logger.warning(f"  - {err}")
            # Não falhar — registrar e continuar, o usuário pode corrigir

        # Adicionar metadata de geração
        edl["_generatedAt"] = datetime.now(timezone.utc).isoformat()
        edl["_model"] = GEMINI_MODEL
        edl["_style"] = args.style
        edl["_validationErrors"] = errors if errors else []

        # Salvar
        output_path = EDITS_DIR / f"{video_name}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(edl, f, indent=2, ensure_ascii=False)

        logger.info(f"EDL salvo: {output_path}")
        logger.info(f"Cortes: {len(edl.get('cuts', []))}")
        logger.info(f"Zooms: {len(edl.get('zoom', []))}")
        logger.info(f"Captions: {len(edl.get('captions', []))}")
        logger.info(f"Motion graphics: {len(edl.get('motionGraphics', []))}")
        logger.info(f"Duração final: {edl.get('durationSeconds', 0)}s")
        logger.info(f"Validação: {'OK' if is_valid else f'{len(errors)} problemas'}")

        update_manifest_stage(
            video_filename, "generateEdl", "done",
            {
                "edlPath": str(output_path.relative_to(PROJECT_ROOT)),
                "edlValidationErrors": len(errors),
            }
        )

    except Exception as e:
        logger.error(f"Geração de EDL falhou: {e}", exc_info=True)
        update_manifest_stage(video_filename, "generateEdl", "error")
        sys.exit(1)


if __name__ == "__main__":
    main()
