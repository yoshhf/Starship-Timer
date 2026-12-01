# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:/Project/oher/StarShip - Timer/starship-timer/main.py'],
    pathex=['C:/Project/oher/StarShip - Timer/starship-timer/src'],
    binaries=[],
    datas=[
        ('C:/Project/oher/StarShip - Timer/starship-timer/assets/chime.wav', 'assets'),
        ('C:/Project/oher/StarShip - Timer/starship-timer/assets/icon.ico', 'assets'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Starship-Timer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:/Project/oher/StarShip - Timer/starship-timer/assets/icon.ico'],
)
