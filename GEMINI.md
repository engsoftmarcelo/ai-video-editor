# AI Video Editor

## Objetivo

Este projeto automatiza a transformação de vídeos brutos em vídeos verticais
profissionais para TikTok, Instagram Reels e YouTube Shorts.

## Arquitetura

Gemini:
- análise de vídeo
- análise de transcrição
- decisões editoriais
- geração de EDL JSON
- controle de qualidade

FFmpeg:
- extração de áudio
- cortes
- concatenação
- conversão
- normalização
- processamento técnico

Remotion:
- captions
- motion graphics
- zooms
- punch-ins
- overlays
- composição final

## Regras

Nunca modificar o vídeo original.

Nunca sobrescrever arquivos em raw/.

Toda decisão editorial deve ser representada no JSON EDL.

Toda execução deve gerar logs.

Toda saída deve ser validada.

Não inventar timestamps.

Não criar cortes sobrepostos sem justificativa.

Manter proporção 9:16 para conteúdo vertical.

Manter elementos importantes dentro das safe zones.

Priorizar clareza da fala.

Evitar excesso de efeitos.

O resultado deve parecer editado por um editor humano profissional,
não por uma máquina tentando provar que descobriu o botão "zoom".

## Pipeline

1. ingest
2. metadata
3. audio extraction
4. transcription
5. content analysis
6. highlight detection
7. EDL generation
8. FFmpeg processing
9. Remotion composition
10. final encoding
11. quality control
12. metadata generation