#!/usr/bin/env python3
"""
process-video.py
────────────────
Etapa 8 do pipeline: processamento FFmpeg baseado no EDL JSON.

- Lê edits/{name}.json
- Executa cortes, resize 9:16, normalização de áudio
- Concatena segmentos selecionados
- Salva em intermediate/{name}_base.mp4

Uso:
  python scripts/process-video.py --video raw/video.mp4
  python scripts/process-video.py --video raw/video.mp4 --edl edits/video.json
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
EDITS_DIR = PROJECT_ROOT / "edits"
INTERMEDIATE_DIR = PROJECT_ROOT / "intermediate"
LOGS_DIR = PROJECT_ROOT / "logs"
MANIFEST_PATH = PROJECT_ROOT / "manifest.json"

# Specs 9:16 para conteúdo vertical
TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920


def setup_logging(video_name: str) -> logging.Logger:
    LOGS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = LOGS_DIR / f"process_video_{video_name}_{timestamp}.log"

    logger = logging.getLogger(f"process-video.{video_name}")
    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger


def cut_segment(
    video_path: Path,
    start: float,
    end: float,
    output_path: Path,
    logger: logging.Logger,
) -> bool:
    """
    Corta um segmento do vídeo original sem re-encode (copy).
    Usa stream copy para máxima velocidade. Re-encode se necessário para keyframes.
    """
    duration = end - start
    cmd = [
        "ffmpeg",
        "-ss", str(start),        # seek antes do input (fast)
        "-i", str(video_path),
        "-t", str(duration),
        "-c:v", "libx264",         # Re-encode para garantir keyframes nos cortes
        "-preset", "fast",
        "-crf", "18",              # Alta qualidade para intermediate
        "-c:a", "aac",
        "-b:a", "192k",
        "-avoid_negative_ts", "make_zero",
        "-y",
        str(output_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error(f"Corte falhou ({start:.2f}-{end:.2f}):\n{result.stderr[-800:]}")
        return False

    logger.debug(f"Segmento cortado: {start:.2f}s → {end:.2f}s ({duration:.2f}s)")
    return True


def concat_segments(segment_paths: list[Path], output_path: Path, logger: logging.Logger) -> bool:
    """
    Concatena segmentos usando o concat demuxer do FFmpeg.
    """
    # Criar arquivo de lista temporário
    list_content = "\n".join(f"file '{str(p)}'" for p in segment_paths)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as f:
        f.write(list_content)
        list_file = f.name

    try:
        cmd = [
            "ffmpeg",
            "-f", "concat",
            "-safe", "0",
            "-i", list_file,
            "-c", "copy",          # Stream copy — já foi re-encoded nos cortes
            "-y",
            str(output_path),
        ]

        logger.info(f"Concatenando {len(segment_paths)} segmentos...")
        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            logger.error(f"Concatenação falhou:\n{result.stderr[-800:]}")
            return False

        logger.info(f"Concatenado: {output_path.name}")
        return True
    finally:
        os.unlink(list_file)


def resize_to_vertical(
    input_path: Path, output_path: Path, logger: logging.Logger
) -> bool:
    """
    Redimensiona vídeo para 1080×1920 (9:16).

    Estratégia:
    - Se o vídeo for landscape (16:9): scale para 1920px de altura, crop para 1080px no centro
    - Se já for vertical: scale para 1080×1920 exato
    - Padding preto se necessário para completar o canvas
    """
    # Primeiro, obter info da resolução atual
    probe_cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_streams", str(input_path),
    ]
    probe_result = subprocess.run(probe_cmd, capture_output=True, text=True)
    probe_data = json.loads(probe_result.stdout)

    width, height = 0, 0
    for stream in probe_data.get("streams", []):
        if stream.get("codec_type") == "video":
            width = stream.get("width", 0)
            height = stream.get("height", 0)
            break

    logger.info(f"Resolução de entrada: {width}x{height}")

    # Definir filtro de escala/crop
    if width > height:
        # Landscape → scale a 1920h, crop central para 1080w
        vf = (
            f"scale=-2:{TARGET_HEIGHT},"
            f"crop={TARGET_WIDTH}:{TARGET_HEIGHT}:"
            f"(iw-{TARGET_WIDTH})/2:0"
        )
    else:
        # Portrait ou quadrado → scale e pad para preencher 9:16
        vf = (
            f"scale={TARGET_WIDTH}:-2,"
            f"pad={TARGET_WIDTH}:{TARGET_HEIGHT}:"
            f"(ow-iw)/2:(oh-ih)/2:black"
        )

    cmd = [
        "ffmpeg",
        "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-c:a", "copy",
        "-y",
        str(output_path),
    ]

    logger.info(f"Redimensionando para {TARGET_WIDTH}×{TARGET_HEIGHT}...")
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        logger.error(f"Resize falhou:\n{result.stderr[-800:]}")
        return False

    logger.info(f"Redimensionado: {output_path.name}")
    return True


def normalize_audio(
    input_path: Path, output_path: Path, logger: logging.Logger
) -> bool:
    """
    Normaliza o áudio usando EBU R128 (loudnorm).
    Dois passes para normalização precisa.
    """
    logger.info("Normalizando áudio (EBU R128, dois passes)...")

    # Passe 1: análise
    cmd1 = [
        "ffmpeg",
        "-i", str(input_path),
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
        "-f", "null",
        "-",
    ]
    result1 = subprocess.run(cmd1, capture_output=True, text=True)

    # Extrair stats do stderr
    stderr = result1.stderr
    json_start = stderr.rfind("{")
    json_end = stderr.rfind("}") + 1

    if json_start == -1:
        logger.warning("Não foi possível extrair stats do loudnorm. Usando normalização simples.")
        # Fallback: normalização simples
        cmd_simple = [
            "ffmpeg", "-i", str(input_path),
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-c:v", "copy",
            "-y", str(output_path),
        ]
        result = subprocess.run(cmd_simple, capture_output=True, text=True)
        return result.returncode == 0

    try:
        loudnorm_stats = json.loads(stderr[json_start:json_end])
    except json.JSONDecodeError:
        logger.warning("Falha ao parsear stats. Normalizando com valores padrão.")
        loudnorm_stats = {}

    # Passe 2: aplicação com stats medidos
    measured_I = loudnorm_stats.get("input_i", "-23.0")
    measured_TP = loudnorm_stats.get("input_tp", "-2.0")
    measured_LRA = loudnorm_stats.get("input_lra", "7.0")
    measured_thresh = loudnorm_stats.get("input_thresh", "-33.0")
    offset = loudnorm_stats.get("target_offset", "0.0")

    af = (
        f"loudnorm=I=-16:TP=-1.5:LRA=11:"
        f"measured_I={measured_I}:measured_TP={measured_TP}:"
        f"measured_LRA={measured_LRA}:measured_thresh={measured_thresh}:"
        f"offset={offset}:linear=true:print_format=summary"
    )

    cmd2 = [
        "ffmpeg",
        "-i", str(input_path),
        "-af", af,
        "-c:v", "copy",
        "-y",
        str(output_path),
    ]
    result2 = subprocess.run(cmd2, capture_output=True, text=True)

    if result2.returncode != 0:
        logger.error(f"Normalização falhou:\n{result2.stderr[-800:]}")
        return False

    logger.info("Áudio normalizado (EBU R128 -16 LUFS)")
    return True


def get_video_duration(path: Path) -> float:
    """Retorna duração do vídeo em segundos via ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    data = json.loads(result.stdout)
    return float(data.get("format", {}).get("duration", 0))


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
    parser = argparse.ArgumentParser(description="Processa vídeo com FFmpeg baseado no EDL")
    parser.add_argument("--video", required=True, help="Caminho para o vídeo (ex: raw/video.mp4)")
    parser.add_argument("--edl", help="Caminho do EDL (padrão: edits/{name}.json)")
    parser.add_argument("--skip-resize", action="store_true", help="Pular resize para 9:16")
    parser.add_argument("--skip-normalize", action="store_true", help="Pular normalização de áudio")
    args = parser.parse_args()

    video_path = PROJECT_ROOT / args.video if not os.path.isabs(args.video) else Path(args.video)
    video_name = video_path.stem
    video_filename = video_path.name

    logger = setup_logging(video_name)
    logger.info("=" * 60)
    logger.info(f"Processando vídeo: {video_path.name}")
    logger.info("=" * 60)

    INTERMEDIATE_DIR.mkdir(exist_ok=True)

    # Carregar EDL
    edl_path = Path(args.edl) if args.edl else EDITS_DIR / f"{video_name}.json"
    if not edl_path.exists():
        logger.error(f"EDL não encontrado: {edl_path}")
        sys.exit(1)

    with open(edl_path, encoding="utf-8") as f:
        edl = json.load(f)

    cuts = edl.get("cuts", [])
    logger.info(f"EDL carregado: {len(cuts)} corte(s)")

    try:
        # Passo 1: Cortar e processar cada segmento
        segment_paths = []
        tmp_dir = INTERMEDIATE_DIR / f"{video_name}_segments"
        tmp_dir.mkdir(exist_ok=True)

        for i, cut in enumerate(cuts):
            seg_path = tmp_dir / f"seg_{i:03d}.mp4"
            ok = cut_segment(video_path, cut["start"], cut["end"], seg_path, logger)
            if not ok:
                logger.error(f"Falha no segmento {i}: {cut}")
                sys.exit(1)
            segment_paths.append(seg_path)

        # Passo 2: Concatenar segmentos
        concat_path = INTERMEDIATE_DIR / f"{video_name}_concat.mp4"
        if len(segment_paths) == 1:
            # Apenas um segmento — copiar diretamente
            import shutil
            shutil.copy2(segment_paths[0], concat_path)
            logger.info(f"Segmento único copiado: {concat_path.name}")
        else:
            ok = concat_segments(segment_paths, concat_path, logger)
            if not ok:
                sys.exit(1)

        # Passo 3: Resize para 9:16
        current_path = concat_path
        if not args.skip_resize:
            resized_path = INTERMEDIATE_DIR / f"{video_name}_resized.mp4"
            ok = resize_to_vertical(current_path, resized_path, logger)
            if not ok:
                sys.exit(1)
            current_path = resized_path

        # Passo 4: Normalização de áudio
        if not args.skip_normalize:
            normalized_path = INTERMEDIATE_DIR / f"{video_name}_normalized.mp4"
            ok = normalize_audio(current_path, normalized_path, logger)
            if not ok:
                sys.exit(1)
            current_path = normalized_path

        # Passo 5: Renomear para arquivo base final
        base_path = INTERMEDIATE_DIR / f"{video_name}_base.mp4"
        import shutil
        shutil.copy2(current_path, base_path)

        duration = get_video_duration(base_path)
        size_mb = base_path.stat().st_size / (1024 * 1024)

        logger.info("=" * 60)
        logger.info(f"Processamento concluído!")
        logger.info(f"Arquivo base: {base_path}")
        logger.info(f"Duração: {duration:.2f}s")
        logger.info(f"Tamanho: {size_mb:.2f}MB")
        logger.info("=" * 60)

        # Copiar para public/ para Remotion
        public_video_dir = PROJECT_ROOT / "public" / "videos"
        public_video_dir.mkdir(parents=True, exist_ok=True)
        public_video_path = public_video_dir / f"{video_name}_base.mp4"
        shutil.copy2(base_path, public_video_path)
        logger.info(f"Copiado para public/: {public_video_path.name}")

        update_manifest_stage(
            video_filename, "processVideo", "done",
            {
                "baseVideoPath": str(base_path.relative_to(PROJECT_ROOT)),
                "baseVideoDurationSec": duration,
                "baseVideoSizeMb": size_mb,
            }
        )

    except Exception as e:
        logger.error(f"Processamento falhou: {e}", exc_info=True)
        update_manifest_stage(video_filename, "processVideo", "error")
        sys.exit(1)


if __name__ == "__main__":
    main()
