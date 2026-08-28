#!/usr/bin/env python3
"""
generate-metadata.py
────────────────────
Etapa 12 do pipeline: gera título, descrição e hashtags com Gemini.

- Carrega transcrição + análise + EDL
- Chama Gemini 2.5 Pro para gerar metadata otimizada para cada plataforma
- Salva em edits/{name}_metadata.json

Uso:
  python scripts/generate-metadata.py --video raw/video.mp4
  python scripts/generate-metadata.py --video raw/video.mp4 --platform tiktok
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
GEMINI_MODEL = os.getenv("GEMINI_META_MODEL", "gemini-2.5-flash")


def setup_logging(video_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"generate_metadata_{video_name}_{timestamp}.log"

    logger = logging.getLogger(f"generate-metadata.{video_name}")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def load_json_safe(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def generate_metadata_with_gemini(
    transcript: dict,
    analysis: dict,
    edl: dict,
    platform: str,
    logger: logging.Logger,
) -> dict:
    """
    Gera metadata otimizada para a plataforma especificada.
    """
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY não configurada.")

    try:
        import google.generativeai as genai
    except ImportError:
        raise ImportError("Execute: pip install google-genai")

    genai.configure(api_key=GEMINI_API_KEY)

    full_text = transcript.get("fullText", "")[:2000]  # Limitar para economizar tokens
    hook_text = analysis.get("hookText", "")
    content_type = analysis.get("contentType", "educational")
    ideal_duration = analysis.get("idealDurationSec", 45)

    base_prompt = ""
    prompt_path = PROMPTS_DIR / "generate-metadata.md"
    if prompt_path.exists():
        with open(prompt_path, encoding="utf-8") as f:
            base_prompt = f.read()

    platform_rules = {
        "tiktok": "TikTok: título curto (max 100 chars), emojis são bem-vindos, 3-5 hashtags trending, CTA no final. Linguagem jovem e direta.",
        "instagram": "Instagram Reels: título engajador, até 2200 chars na descrição, hashtags relevantes (5-15), CTA para salvar/compartilhar.",
        "shorts": "YouTube Shorts: título com keyword principal no início, descrição com timestamps se houver tópicos, 3-8 hashtags específicos do nicho.",
    }

    platform_rule = platform_rules.get(platform, platform_rules["tiktok"])

    prompt = f"""{base_prompt}

## Contexto do vídeo

- **Tipo de conteúdo:** {content_type}
- **Duração:** {ideal_duration}s
- **Hook:** "{hook_text}"
- **Transcrição (resumo):** {full_text[:500]}

## Plataforma alvo

{platform_rule}

## Sua tarefa

Gere metadata otimizada para este vídeo no formato JSON:

{{
  "platform": "{platform}",
  "title": "Título otimizado com keyword principal",
  "description": "Descrição completa com CTA, emojis e contexto",
  "hashtags": ["#hashtag1", "#hashtag2", "#hashtag3"],
  "cta": "Texto de call-to-action para incluir no vídeo",
  "thumbnailText": "Texto curto para thumbnail (max 5 palavras)",
  "seoKeywords": ["keyword1", "keyword2"],
  "bestPostingTime": "Sugestão de horário ideal para postar",
  "notes": "Dicas extras para maximizar alcance"
}}

Retorne APENAS o JSON.
"""

    model = genai.GenerativeModel(
        GEMINI_MODEL,
        generation_config={"response_mime_type": "application/json"},
    )

    logger.info(f"Gerando metadata para {platform} com {GEMINI_MODEL}...")
    response = model.generate_content([prompt])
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
    parser = argparse.ArgumentParser(description="Gera metadata do vídeo com Gemini")
    parser.add_argument("--video", required=True, help="Caminho para o vídeo (ex: raw/video.mp4)")
    parser.add_argument(
        "--platform",
        choices=["tiktok", "instagram", "shorts", "all"],
        default="all",
        help="Plataforma (padrão: all)",
    )
    args = parser.parse_args()

    video_path = PROJECT_ROOT / args.video if not os.path.isabs(args.video) else Path(args.video)
    video_name = video_path.stem
    video_filename = video_path.name

    logger = setup_logging(video_name)
    logger.info("=" * 60)
    logger.info(f"Gerando metadata: {video_path.name} (plataforma: {args.platform})")
    logger.info("=" * 60)

    transcript = load_json_safe(TRANSCRIPTS_DIR / f"{video_name}.json")
    analysis = load_json_safe(ANALYSIS_DIR / f"{video_name}.json")
    edl = load_json_safe(EDITS_DIR / f"{video_name}.json")

    if not transcript and not analysis:
        logger.error("Transcrição e análise não encontradas. Execute as etapas anteriores.")
        sys.exit(1)

    platforms = ["tiktok", "instagram", "shorts"] if args.platform == "all" else [args.platform]

    try:
        all_metadata = {
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "videoFile": str(video_path.relative_to(PROJECT_ROOT)),
            "platforms": {},
        }

        for platform in platforms:
            meta = generate_metadata_with_gemini(transcript, analysis, edl, platform, logger)
            all_metadata["platforms"][platform] = meta
            logger.info(f"✓ {platform}: '{meta.get('title', '')[:60]}'")

        # Salvar
        output_path = EDITS_DIR / f"{video_name}_metadata.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(all_metadata, f, indent=2, ensure_ascii=False)

        logger.info(f"Metadata salva: {output_path}")

        update_manifest_stage(
            video_filename, "generateMetadata", "done",
            {"metadataPath": str(output_path.relative_to(PROJECT_ROOT))}
        )

    except Exception as e:
        logger.error(f"Geração de metadata falhou: {e}", exc_info=True)
        update_manifest_stage(video_filename, "generateMetadata", "error")
        sys.exit(1)


if __name__ == "__main__":
    main()
