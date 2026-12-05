# -*- mode: python ; coding: utf-8 -*-
# Linux build: a folder (onedir), packaged afterwards as .deb, .rpm and AppImage by packaging/build-linux.sh.

a = Analysis(
    ['scripts/run_gui.py'],
    pathex=['.'],
    binaries=[],
    datas=[('rill/assets', 'rill/assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["numpy", "PySide6.QtMultimedia", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtOpenGL",
              "PySide6.QtNetwork", "tkinter"],
    noarchive=False,
    optimize=0,
)
_DROP = ("avcodec", "avformat", "avutil", "swscale", "swresample", "Qt6Quick", "Qt6Qml", "Qt6Multimedia",
         "Qt6OpenGL", "Qt6VirtualKeyboard", "Qt6ShaderTools")
a.binaries = [b for b in a.binaries if not any(k.lower() in b[0].lower() for k in _DROP)]
pyz = PYZ(a.pure)

exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='rill', debug=False, strip=False, upx=False, console=True)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='rill')
