# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['scripts/run_gui.py'],
    pathex=['.'],
    binaries=[],
    datas=[('rill/assets', 'rill/assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # numpy: only scripts/make_stones.py; Qt parts Rill does not use (sounds
    # play through winsound on Windows).
    excludes=["numpy", "PySide6.QtMultimedia", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtOpenGL",
              "PySide6.QtNetwork", "tkinter"],
    noarchive=False,
    optimize=0,
)
# Libraries pulled in by the above, and Qt's software OpenGL (20 MB; Rill
# draws through the system's own graphics).
_DROP = ("opengl32sw", "avcodec", "avformat", "avutil", "swscale", "swresample", "Qt6Quick", "Qt6Qml", "Qt6Multimedia",
         "Qt6OpenGL", "Qt6VirtualKeyboard", "qtvirtualkeyboard", "Qt6ShaderTools", "d3dcompiler")
a.binaries = [b for b in a.binaries if not any(k.lower() in b[0].lower() for k in _DROP)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='rill-windows',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX made every start decompress the Qt libraries (seconds)
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['rill/assets/logo.ico'],
)
