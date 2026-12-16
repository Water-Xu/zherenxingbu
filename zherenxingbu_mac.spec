# -*- mode: python ; coding: utf-8 -*-
"""Mac 单机包。不签名证书，不打进联机同步和自动更新。"""
import re


def _extra_datas():
    try:
        import certifi
    except Exception:
        return []
    pem = certifi.where()
    if not pem:
        return []
    return [(pem, "certifi")]

_version = "1.2.1"
try:
    _text = open("app/version.py", encoding="utf-8").read()
    _found = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', _text)
    if _found:
        _version = _found.group(1)
except OSError:
    pass

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=_extra_datas(),
    hiddenimports=[
        "PyQt6.sip",
        "certifi",
        "_scproxy",
        "objc",
        "AppKit",
        "Foundation",
        "fitz",
        "pymupdf",
        "app.runtime",
        "app.pdfio",
        "app.qtcompat",
        "app.overlay",
        "app.scrollcap",
        "app.jobs",
        "app.main_window",
        "app.ai_client",
        "app.store",
        "app.progress",
        "app.applog",
        "app.settings_page",
        "app.version",
        "app.platform_support",
        "app.hotkey",
        "app.autostart",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["app.hub", "app.updater", "server", "server.app", "winreg"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ZheRenXingBu",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/icon.icns",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="ZheRenXingBu",
)
app = BUNDLE(
    coll,
    name="这人行不.app",
    icon="assets/icon.icns",
    bundle_identifier="com.zherenxingbu.standalone",
    info_plist={
        "CFBundleExecutable": "ZheRenXingBu",
        "CFBundleName": "这人行不",
        "CFBundleDisplayName": "这人行不？",
        "CFBundleShortVersionString": _version,
        "CFBundleVersion": _version,
        "CFBundleDevelopmentRegion": "zh_CN",
        "LSMinimumSystemVersion": "11.0",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,
        "NSScreenCaptureUsageDescription": "框选简历时需要截取屏幕上的内容。",
        "NSAccessibilityUsageDescription": "把长简历滚成一张图时，需要模拟滚轮。",
        "NSAppleEventsUsageDescription": "用来打开已经保存的简历文件。",
    },
)
