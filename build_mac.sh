#!/bin/bash
# Mac 单机包。不要开发者证书。Apple 芯片只做临时签名，方便系统允许启动。
set -euo pipefail
cd "$(dirname "$0")"

if [ "$(uname -s)" != "Darwin" ]; then
  echo "要在 Mac 上运行。这台不是 Mac，打不出 .app。"
  exit 1
fi

pick_python() {
  local cmd ver major minor
  for cmd in python3.12 python3.11 python3.10 python3; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
      continue
    fi
    ver="$("$cmd" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
    major="${ver%%.*}"
    minor="${ver#*.}"
    if [ "$major" = "3" ] && [ "$minor" -ge 10 ] && [ "$minor" -le 14 ]; then
      echo "$cmd"
      return 0
    fi
  done
  return 1
}

make_icns() {
  local set="assets/icon.iconset"
  rm -rf "$set"
  mkdir -p "$set"
  sips -z 16 16 assets/icon.png --out "$set/icon_16x16.png" >/dev/null
  sips -z 32 32 assets/icon.png --out "$set/icon_16x16@2x.png" >/dev/null
  sips -z 32 32 assets/icon.png --out "$set/icon_32x32.png" >/dev/null
  sips -z 64 64 assets/icon.png --out "$set/icon_32x32@2x.png" >/dev/null
  sips -z 128 128 assets/icon.png --out "$set/icon_128x128.png" >/dev/null
  sips -z 256 256 assets/icon.png --out "$set/icon_128x128@2x.png" >/dev/null
  sips -z 256 256 assets/icon.png --out "$set/icon_256x256.png" >/dev/null
  sips -z 512 512 assets/icon.png --out "$set/icon_256x256@2x.png" >/dev/null
  sips -z 512 512 assets/icon.png --out "$set/icon_512x512.png" >/dev/null
  sips -z 1024 1024 assets/icon.png --out "$set/icon_512x512@2x.png" >/dev/null
  iconutil -c icns "$set" -o assets/icon.icns
  rm -rf "$set"
}

PY="$(pick_python)" || {
  echo "需要 Python 3.10 到 3.13 的 arm64 版。请装 python.org 的 3.12，不要用 Intel 版。"
  exit 1
}

echo "使用 $("$PY" -c 'import sys; print(sys.executable)')"
rm -rf .venv-mac
"$PY" -m venv .venv-mac
# shellcheck disable=SC1091
source .venv-mac/bin/activate
HOST_ARCH="$(uname -m)"
PY_ARCH="$(python -c 'import platform; print(platform.machine())')"
if [ "$PY_ARCH" != "$HOST_ARCH" ]; then
  echo "Python 是 $PY_ARCH，这台电脑是 $HOST_ARCH。MacBook Neo 必须用 arm64 的 Python，否则一打开就崩。"
  exit 1
fi
python -m pip install --upgrade pip
python -m pip install -r requirements-mac.txt
python generate_icon.py
if [ ! -f assets/icon.icns ]; then
  make_icns
fi

python -m PyInstaller --noconfirm --clean zherenxingbu_mac.spec

APP="dist/这人行不.app"
if [ ! -d "$APP" ]; then
  echo "没有打出 $APP"
  exit 1
fi
BIN="$APP/Contents/MacOS/ZheRenXingBu"
if [ ! -x "$BIN" ]; then
  echo "没有可执行文件 $BIN"
  exit 1
fi
if ! file "$BIN" | grep -q "$HOST_ARCH"; then
  echo "打出来的程序芯片和这台电脑不一致，M4 上会一打开就崩。"
  file "$BIN"
  exit 1
fi

if find "$APP" \( -name 'hub.py' -o -name 'updater.py' -o -name 'hub.pyc' -o -name 'updater.pyc' \) | grep -q .; then
  echo "打包结果里还有联机模块，已停止。"
  exit 1
fi

# 不要 codesign --deep。--deep 会拆掉 Qt 的签名，M4 上一启动就被系统杀掉。
# 这里只给外壳做临时签名，不是开发者证书。
codesign --force --sign - "$APP" || true
xattr -cr "$APP" || true
if codesign -dv "$APP" 2>&1 | grep -q "Authority=Developer ID"; then
  echo "打上了开发者证书。这次要的是没有证书的包。"
  exit 1
fi

rm -rf dist/mac-pack
mkdir -p dist/mac-pack
cp -R "$APP" dist/mac-pack/
cat > dist/mac-pack/先看我.txt << 'EOF'
这人行不？ Mac 单机版
没有苹果开发者证书，所以第一次不能直接双击。

1. 把「这人行不.app」拖进「应用程序」
2. 按住 Control 点它，选「打开」，再点「打开」
3. 若系统仍拦住：系统设置 → 隐私与安全性 → 仍要打开
4. 打开后到「设置 → 开发者模式」，填模型、密钥、API，点保存
5. 系统设置 → 隐私与安全性 → 屏幕录制，勾选「这人行不」
   长图滚动还要在「辅助功能」里勾选「这人行不」
6. 改完权限后退出再打开一次
7. 快捷键 Ctrl+Alt+R（Mac 上是 Control+Option+R）框选简历，或打开 PDF
8. 若一打开就退出，把下面这个文件发出来：
   ~/Library/Application Support/ZheRenXingBu/crash.log

岗位、偏好、招聘进展都只存在这台电脑：
~/Library/Application Support/ZheRenXingBu
没有联机同步，也不会检查更新。
EOF

rm -f "dist/这人行不-mac.zip" "dist/zherenxingbu-mac.zip"
ditto -c -k dist/mac-pack "dist/这人行不-mac.zip"
cp "dist/这人行不-mac.zip" "dist/zherenxingbu-mac.zip"
echo "完成：dist/这人行不-mac.zip"
echo "完成：dist/zherenxingbu-mac.zip"
echo "应用：dist/这人行不.app"
