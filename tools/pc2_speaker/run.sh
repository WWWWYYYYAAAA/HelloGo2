#!/bin/bash
# 使用系统解释器，只开放本目录的依赖和已经验证过的 Cyclone DDS。
set -eu
cd "$(dirname "$0")"
export PYTHONPATH="$PWD/deps"
export CYCLONEDDS_HOME="$HOME/cyclonedds/install"
export LD_LIBRARY_PATH="$CYCLONEDDS_HOME/lib"
export OPENBLAS_NUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1
unset CYCLONEDDS_URI
exec /usr/bin/python3 -S -u -m tools.speaker "$@"
