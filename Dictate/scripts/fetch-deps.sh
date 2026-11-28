#!/bin/bash
# 下载固定版本的 sherpa-onnx 动态库和头文件（放到 Dictate/Vendor/），
# 以及 X-ASR 识别模型（放到 ~/Library/Application Support/Dictate/models/）。
# 已经下载好的部分会跳过，可以重复运行。
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "$(uname -m)" != arm64 ]]; then
  echo "只支持 Apple 芯片（arm64）的 Mac" >&2
  exit 1
fi

VERSION=v2.0.3
LIB_NAME=sherpa-onnx-$VERSION-osx-arm64-shared-no-tts-lib
LIB_SHA256=fb8854a17d2abd0704217da577a555a6b4b949f509f54f6e5386ded7c74b8818
HEADER_SHA256=1f738de63a206328253ff471edda96b011fa1bd6f2a028f82967a7761abc2edd
MODEL_NAME=sherpa-onnx-x-asr-zipformer-transducer-zh-en-punct-int8-2026-06-03
MODEL_SHA256=5d02c36d7b44e886b7c8f0d8e051f8713acab96c264bb6ef9e718be39a6a2224
MODEL_FILES=(encoder-epoch-99-avg-1.int8.onnx decoder-epoch-99-avg-1.onnx joiner-epoch-99-avg-1.int8.onnx tokens.txt)
MODELS="$HOME/Library/Application Support/Dictate/models"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

check() {  # check 文件 期望的sha256
  local actual
  actual=$(shasum -a 256 "$1" | cut -d' ' -f1)
  if [[ "$actual" != "$2" ]]; then
    echo "校验失败：$1" >&2
    exit 1
  fi
}

if [[ -f Vendor/lib/libsherpa-onnx-c-api.dylib && -f Vendor/lib/libonnxruntime.dylib && -f Vendor/include/c-api.h ]]; then
  echo "sherpa-onnx 已存在，跳过"
else
  echo "下载 sherpa-onnx $VERSION……"
  curl -fL --progress-bar -o "$TMP/lib.tar.bz2" \
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/$VERSION/$LIB_NAME.tar.bz2"
  check "$TMP/lib.tar.bz2" "$LIB_SHA256"
  curl -fsSL -o "$TMP/c-api.h" \
    "https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/$VERSION/sherpa-onnx/c-api/c-api.h"
  check "$TMP/c-api.h" "$HEADER_SHA256"
  tar xjf "$TMP/lib.tar.bz2" -C "$TMP"
  # 先在临时目录里放齐，再整体换上，中途中断不会留下看似完整的半成品。
  mkdir -p "$TMP/Vendor/lib" "$TMP/Vendor/include"
  mv "$TMP/$LIB_NAME/lib/libsherpa-onnx-c-api.dylib" "$TMP/$LIB_NAME/lib/libonnxruntime.dylib" "$TMP/Vendor/lib/"
  mv "$TMP/c-api.h" "$TMP/Vendor/include/"
  rm -rf Vendor
  mv "$TMP/Vendor" Vendor
fi

model_complete() {
  local file
  for file in "${MODEL_FILES[@]}"; do
    [[ -f "$MODELS/$MODEL_NAME/$file" ]] || return 1
  done
}

if model_complete; then
  echo "识别模型已存在，跳过"
else
  echo "下载 X-ASR 识别模型（约 140 MB）……"
  curl -fL --progress-bar -o "$TMP/model.tar.bz2" \
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$MODEL_NAME.tar.bz2"
  check "$TMP/model.tar.bz2" "$MODEL_SHA256"
  tar xjf "$TMP/model.tar.bz2" -C "$TMP"
  mkdir "$TMP/model"
  for file in "${MODEL_FILES[@]}"; do
    mv "$TMP/$MODEL_NAME/$file" "$TMP/model/"
  done
  mv "$TMP/$MODEL_NAME/test_wavs" "$TMP/model/"
  mkdir -p "$MODELS"
  rm -rf "${MODELS:?}/$MODEL_NAME"
  mv "$TMP/model" "$MODELS/$MODEL_NAME"
fi

echo "完成：动态库在 Dictate/Vendor/，模型在 $MODELS/$MODEL_NAME"
