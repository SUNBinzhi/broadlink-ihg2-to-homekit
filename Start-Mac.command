#!/bin/sh
cd "$(dirname "$0")" || exit 1
if ! python3 -c 'import sys, tkinter; assert sys.version_info >= (3,10)' 2>/dev/null; then
  echo '请从 python.org 安装带 Tk 的 Python 3.10 或更新版本。'
  exit 1
fi
exec python3 tools/check.py
