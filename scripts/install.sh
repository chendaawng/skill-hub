#!/bin/bash
# 一条命令安装：
#   curl -fsSL https://raw.githubusercontent.com/chendaawng/skill-hub/main/scripts/install.sh | bash
#
# 做三件事：克隆仓库 → 建虚拟环境装依赖 → 打包 Skill Hub.app 到 ~/Applications
# 用 curl 下载的文件不带 quarantine 标记，装出来的 App 双击即可运行，没有 Gatekeeper 弹窗。
set -euo pipefail

REPO="https://github.com/chendaawng/skill-hub.git"
DEST="${SKILLHUB_DIR:-$HOME/.local/share/skill-hub}"

say() { printf '\033[1m==> %s\033[0m\n' "$1"; }

command -v python3 >/dev/null 2>&1 || { echo "需要 Python 3.9+"; exit 1; }
command -v git >/dev/null 2>&1 || { echo "需要 git"; exit 1; }

if [ -d "$DEST/.git" ]; then
  say "更新已有安装：$DEST"
  git -C "$DEST" pull --ff-only
else
  say "克隆到 $DEST"
  mkdir -p "$(dirname "$DEST")"
  git clone --depth 1 "$REPO" "$DEST"
fi

say "安装依赖"
[ -d "$DEST/.venv" ] || python3 -m venv "$DEST/.venv"
"$DEST/.venv/bin/python" -m pip install -q --upgrade pip
"$DEST/.venv/bin/python" -m pip install -q -r "$DEST/requirements.txt"

say "构建 App"
"$DEST/scripts/build-app.sh"

say "完成"
echo "    打开：open \"$HOME/Applications/Skill Hub.app\""
echo "    或者直接运行界面：$DEST/.venv/bin/python $DEST/app.py"
