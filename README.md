# AI Video Editor

Pipeline automatizado para transformar vídeos brutos em Reels/TikTok/Shorts profissionais.

**Stack**: Gemini 2.5 Pro · FFmpeg · Remotion · Whisper.cpp

---

## Pré-requisitos

- Node.js 20+
- Python 3.11+
- FFmpeg instalado e no PATH
- `GEMINI_API_KEY` (obtenha em [aistudio.google.com](https://aistudio.google.com))

## Instalação

```bash
# Dependências Node
npm install

# Dependências Python
pip install -r requirements.txt

# Variáveis de ambiente
cp .env.example .env
# Edite .env e adicione sua GEMINI_API_KEY
```

---

## Uso rápido

### Pipeline completo (uma linha)

```bash
# Coloque seu vídeo em raw/ e execute:
python scripts/run-pipeline.py --video raw/meu_video.mp4
```

O pipeline executa automaticamente todas as etapas e gera:
- `edits/meu_video.json` — EDL com todas as decisões editoriais
- `intermediate/meu_video_base.mp4` — vídeo processado pelo FFmpeg
- `renders/tiktok/meu_video.mp4` — versão final renderizada pelo Remotion
- `renders/instagram/meu_video.mp4`
- `renders/shorts/meu_video.mp4`
- `edits/meu_video_metadata.json` — título, descrição e hashtags
- `logs/meu_video_qc.json` — relatório de qualidade

### Executar etapas individualmente

```bash
# 1. Detectar e registrar vídeo
python scripts/ingest.py --video raw/meu_video.mp4

# 2. Extrair metadata técnica
python scripts/get-metadata.py --video raw/meu_video.mp4

# 3. Extrair áudio (WAV para Whisper + M4A para APIs)
python scripts/extract-audio.py --video raw/meu_video.mp4

# 4. Transcrever (Whisper local por padrão)
python scripts/transcribe.py --video raw/meu_video.mp4
# ou com Gemini API:
python scripts/transcribe.py --video raw/meu_video.mp4 --provider gemini

# 5. Analisar conteúdo com Gemini
python scripts/analyze.py --video raw/meu_video.mp4

# 6. Gerar EDL JSON
python scripts/generate-edl.py --video raw/meu_video.mp4 --style educational

# 7. Processar vídeo com FFmpeg (cortes, 9:16, normalização)
python scripts/process-video.py --video raw/meu_video.mp4

# 8. Renderizar com Remotion (all platforms)
npm run render -- --video raw/meu_video.mp4

# 9. Quality Control
python scripts/quality-control.py --video raw/meu_video.mp4

# 10. Gerar título/descrição/hashtags
python scripts/generate-metadata.py --video raw/meu_video.mp4
```

### Pular etapas ou reiniciar de uma etapa específica

```bash
# Pular QC e metadata
python scripts/run-pipeline.py --video raw/video.mp4 --skip qc,gen-metadata

# Recomeçar a partir da análise (se já transcreveu)
python scripts/run-pipeline.py --video raw/video.mp4 --from-step analyze

# Executar apenas algumas etapas
python scripts/run-pipeline.py --video raw/video.mp4 --steps ingest,metadata,extract-audio

# Não parar ao encontrar erros
python scripts/run-pipeline.py --video raw/video.mp4 --no-fail-fast
```

### Remotion Studio (preview interativo)

```bash
npm run dev
# Abrir http://localhost:3000/ReelComposition
```

---

## Estrutura do projeto

```
ai-video-editor/
├── raw/                    # Vídeos brutos (nunca modificados)
├── audio/                  # Áudios extraídos (.wav, .m4a)
├── transcripts/            # JSON de transcrição + captions
├── analysis/               # Análise de conteúdo (Gemini)
├── edits/                  # EDL JSON + metadata gerada
├── intermediate/           # Processamento FFmpeg
├── renders/
│   ├── tiktok/             # Vídeos finais TikTok
│   ├── instagram/          # Vídeos finais Instagram Reels
│   └── shorts/             # Vídeos finais YouTube Shorts
├── thumbnails/             # Capas geradas
├── public/
│   ├── videos/             # Vídeos base para Remotion
│   ├── captions/           # JSONs de captions para Remotion
│   └── sfx/                # Sound effects (.mp3)
├── logs/                   # Logs de execução e relatórios QC
├── config/
│   ├── prompts/            # Prompts Gemini (analyze, edl, qc, metadata)
│   └── presets/            # Configs FFmpeg, captions, plataformas
├── scripts/
│   ├── get-metadata.py     # ffprobe → manifest.json
│   ├── ingest.py           # Detectar e registrar vídeos
│   ├── extract-audio.py    # FFmpeg → WAV 16kHz + M4A
│   ├── transcribe.py       # Whisper/Gemini → captions JSON
│   ├── analyze.py          # Gemini → análise de conteúdo
│   ├── generate-edl.py     # Gemini → EDL JSON
│   ├── process-video.py    # FFmpeg → cortes/resize/loudnorm
│   ├── quality-control.py  # Gemini → relatório QC
│   ├── generate-metadata.py # Gemini → título/descrição/hashtags
│   ├── run-pipeline.py     # Orquestrador principal
│   ├── transcribe-whisper.ts # Whisper.cpp via Node.js
│   └── render.ts           # renderMedia() Remotion
└── src/
    ├── types/
    │   ├── edl.ts           # Schema Zod do EDL
    │   └── transcript.ts    # Tipos de transcrição
    ├── lib/
    │   └── edl-to-remotion-props.ts # Conversor EDL → Remotion props
    ├── compositions/
    │   └── ReelComposition.tsx # Composição principal 1080×1920
    ├── components/
    │   ├── VideoLayer.tsx   # Vídeo base (OffthreadVideo)
    │   ├── CaptionLayer.tsx # Legendas com word highlighting
    │   ├── ZoomLayer.tsx    # Punch-in com spring()
    │   ├── MotionGraphics.tsx # Lower thirds, CTAs, títulos
    │   ├── SoundLayer.tsx   # Música + SFX
    │   └── SafeZoneOverlay.tsx # Safe zones no Studio
    ├── Composition.tsx      # Export das composições
    └── Root.tsx             # Entry point Remotion
```

---

## Formato EDL JSON

O EDL é o formato central que controla todas as decisões editoriais:

```json
{
  "version": "1.0",
  "video": "raw/meu_video.mp4",
  "format": "9:16",
  "durationSeconds": 45,
  "cuts": [
    { "start": 3.2, "end": 18.5, "label": "hook" },
    { "start": 22.0, "end": 47.0, "label": "valor_principal" }
  ],
  "zoom": [
    { "start": 0.5, "end": 2.5, "scale": 1.2, "anchorX": 0.5, "anchorY": 0.3, "type": "punch_in" }
  ],
  "captions": [
    { "start": 0.0, "end": 3.0, "text": "Você sabia disso?", "highlightWords": ["sabia"] }
  ],
  "music": { "track": "none", "volumeDb": -18, "fadeInSec": 1, "fadeOutSec": 2 },
  "soundEffects": [
    { "time": 0.5, "type": "whoosh", "volumeDb": -6 }
  ],
  "color": { "preset": "neutral", "saturation": 1.1 },
  "motionGraphics": [
    { "start": 42, "end": 45, "type": "cta", "text": "Segue para mais!" }
  ],
  "export": { "platforms": ["tiktok", "instagram", "shorts"], "fps": 30, "crf": 20 },
  "metadata": {
    "title": "Você sabia disso sobre programação?",
    "hashtags": ["#programacao", "#dev", "#tech"]
  }
}
```

---

## Regras do projeto

- Nunca modificar arquivos em `raw/`
- Toda decisão editorial fica representada no EDL JSON
- Toda execução gera logs em `logs/`
- Toda saída é validada antes de prosseguir
- Manter proporção 9:16 para conteúdo vertical
- Elementos importantes dentro das safe zones
- O resultado deve parecer editado por um editor humano profissional

---

## Sound effects

Adicione arquivos de SFX em `public/sfx/`:
- `public/sfx/whoosh.mp3` — para zooms/punch-ins
- `public/sfx/pop.mp3` — para revelações
- `public/sfx/swoosh.mp3` — para transições
- `public/sfx/ding.mp3` — para conclusões positivas
- `public/sfx/bass_drop.mp3` — para momentos de impacto
