#!/usr/bin/env python3
"""
get-metadata.py
───────────────
Extrai metadata técnica de um arquivo de vídeo usando ffprobe.
Salva o resultado em manifest.json na raiz do projeto.

Uso:
  python scripts/get-metadata.py --video raw/video.mp4
  python scripts/get-metadata.py --video raw/video.mp4 --output manifest.json
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent


def run_ffprobe(video_path: str) -> dict:
    """
    Roda ffprobe para extrair metadata técnica completa do vídeo.
    Retorna dict com streams e format info.
    """
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        "-show_format",
        str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def parse_video_stream(streams: list) -> dict:
    """Extrai informações do stream de vídeo."""
    for s in streams:
        if s.get("codec_type") == "video":
            # Parse frame rate (pode ser "30000/1001" ou "30/1")
            avg_fps_raw = s.get("avg_frame_rate", "0/1")
            num, den = avg_fps_raw.split("/")
            fps = round(int(num) / int(den), 3) if int(den) > 0 else 0

            r_frame_rate_raw = s.get("r_frame_rate", "0/1")
            num2, den2 = r_frame_rate_raw.split("/")
            r_fps = round(int(num2) / int(den2), 3) if int(den2) > 0 else 0

            duration = float(s.get("duration", 0))

            return {
                "codec": s.get("codec_name", "unknown"),
                "profile": s.get("profile", ""),
                "width": s.get("width", 0),
                "height": s.get("height", 0),
                "aspectRatio": s.get("display_aspect_ratio", ""),
                "fps": fps,
                "rFps": r_fps,
                "durationSec": duration,
                "bitRateKbps": round(int(s.get("bit_rate", 0)) / 1000),
                "pixelFormat": s.get("pix_fmt", ""),
                "rotation": int(s.get("tags", {}).get("rotate", 0)),
                "isVertical": s.get("height", 0) > s.get("width", 0),
            }
    return {}


def parse_audio_stream(streams: list) -> dict:
    """Extrai informações do stream de áudio."""
    for s in streams:
        if s.get("codec_type") == "audio":
            return {
                "codec": s.get("codec_name", "unknown"),
                "sampleRateHz": int(s.get("sample_rate", 0)),
                "channels": s.get("channels", 0),
                "channelLayout": s.get("channel_layout", ""),
                "bitRateKbps": round(int(s.get("bit_rate", 0)) / 1000),
                "durationSec": float(s.get("duration", 0)),
            }
    return {}


def parse_format(fmt: dict) -> dict:
    """Extrai informações do container."""
    return {
        "formatName": fmt.get("format_name", ""),
        "formatLongName": fmt.get("format_long_name", ""),
        "durationSec": float(fmt.get("duration", 0)),
        "sizeMb": round(int(fmt.get("size", 0)) / (1024 * 1024), 2),
        "bitRateKbps": round(int(fmt.get("bit_rate", 0)) / 1000),
        "nbStreams": fmt.get("nb_streams", 0),
        "tags": fmt.get("tags", {}),
    }


def get_metadata(video_path: str) -> dict:
    """
    Retorna dict completo de metadata de um vídeo.
    """
    path = Path(video_path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {video_path}")

    ffprobe_data = run_ffprobe(path)
    streams = ffprobe_data.get("streams", [])
    fmt = ffprobe_data.get("format", {})

    video_stream = parse_video_stream(streams)
    audio_stream = parse_audio_stream(streams)
    format_info = parse_format(fmt)

    return {
        "filePath": str(path.resolve()),
        "fileName": path.name,
        "fileExtension": path.suffix.lower(),
        "analyzedAt": datetime.now(timezone.utc).isoformat(),
        "video": video_stream,
        "audio": audio_stream,
        "format": format_info,
        "status": "pending",  # updated by pipeline stages
    }


def update_manifest(manifest_path: Path, video_path: str, metadata: dict) -> dict:
    """
    Carrega manifest.json existente e adiciona/atualiza entrada do vídeo.
    Cria manifest.json se não existir.
    """
    manifest = {}
    if manifest_path.exists():
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)

    videos = manifest.get("videos", {})
    video_key = Path(video_path).name
    videos[video_key] = metadata
    manifest["videos"] = videos
    manifest["updatedAt"] = datetime.now(timezone.utc).isoformat()

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    return manifest


def main():
    parser = argparse.ArgumentParser(
        description="Extrai metadata de vídeos usando ffprobe"
    )
    parser.add_argument("--video", required=True, help="Caminho para o arquivo de vídeo")
    parser.add_argument(
        "--output",
        default="manifest.json",
        help="Caminho do manifest (padrão: manifest.json)",
    )
    parser.add_argument("--print", action="store_true", help="Imprime metadata no stdout")
    args = parser.parse_args()

    video_path = PROJECT_ROOT / args.video if not os.path.isabs(args.video) else args.video
    manifest_path = PROJECT_ROOT / args.output

    print(f"[get-metadata] Analisando: {video_path}")

    try:
        metadata = get_metadata(str(video_path))
    except subprocess.CalledProcessError as e:
        print(f"[get-metadata] ERRO: ffprobe falhou — {e.stderr}", file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError as e:
        print(f"[get-metadata] ERRO: {e}", file=sys.stderr)
        sys.exit(1)

    manifest = update_manifest(manifest_path, str(video_path), metadata)

    print(f"[get-metadata] Manifest atualizado: {manifest_path}")
    print(f"[get-metadata] Duração: {metadata['format']['durationSec']:.2f}s")
    print(f"[get-metadata] Resolução: {metadata['video'].get('width')}x{metadata['video'].get('height')}")
    print(f"[get-metadata] FPS: {metadata['video'].get('fps')}")
    print(f"[get-metadata] Vertical: {metadata['video'].get('isVertical')}")

    if args.print:
        print(json.dumps(metadata, indent=2, ensure_ascii=False))

    return metadata


if __name__ == "__main__":
    main()
