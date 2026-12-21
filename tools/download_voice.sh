#!/usr/bin/env bash
# 在联网电脑下载语音模型。部署时只需拷贝解压后的模型目录。
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-en}" in
    en)
        name=vits-piper-en_US-lessac-medium
        digest=9e3febfacf0abf4270172d2958bcec246032b7e88efc2720840cc80c93de334e
        files=("$name")
        ;;
    zh)
        name=vits-melo-tts-zh_en
        digest=e58351ed7149f290a54534538badd4077cdbe6fddc964b24d0bee870415d1514
        files=("$name"/{model.onnx,lexicon.txt,tokens.txt,README.md,LICENSE})
        ;;
    *) echo "用法：bash tools/download_voice.sh [en|zh]" >&2; exit 2 ;;
esac
archive=$(mktemp)
trap 'rm -f "$archive"' EXIT
curl -fL --retry 2 "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/$name.tar.bz2" -o "$archive"
echo "$digest  $archive" | sha256sum -c -
mkdir -p models
tar -xjf "$archive" -C models "${files[@]}"
echo "语音模型已放在 models/$name"
