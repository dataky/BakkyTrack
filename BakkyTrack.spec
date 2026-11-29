# -*- mode: python ; coding: utf-8 -*-
import os


a = Analysis(
    ['main.py'],
    pathex=['rlapi-py-main'],
    binaries=[],
    datas=[('all rank', 'all rank'), ('Playlist', 'Playlist'), ('themes', 'themes'), ('overlays', 'overlays'), ('gamepad', 'gamepad'), ('logo.png', '.'), ('logo.ico', '.'), ('rlapi-py-main/rlapi', 'rlapi')]
          + [(f'translations/bakkytrack_{locale}.qm', 'translations') for locale in ('en', 'de', 'fr')],
    hiddenimports=[
        'PyQt6.QtSvg',
        'httpx',
        'websockets',
        'certifi',
        'pygame',
        # pycaw calls session.Process.name(), which requires psutil at runtime.
        'psutil',
    ],
    # Keep pycaw's psutil, rlapi's httpx and websockets, and certifi for SSL.
    excludes=[
        'tkinter', 'matplotlib', 'numpy', 'PIL', '_pytest', 'pytest', 'unittest',
        # PyAutoGUI pulls in OpenCV through PyScreeze. BakkyTrack uses neither
        # OpenCV nor its NumPy dependency.
        'cv2',
        # The overlay controller is now rendered by ui/controller_render.py
        # (QPainter + QSvgRenderer): no more web engines are required.
        'PyQt6.QtWebEngineWidgets', 'PyQt6.QtWebEngineCore',
        'PyQt6.QtWebEngineQuick', 'PyQt6.QtWebChannel',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    noarchive=False,
    optimize=0,
)

# ── Post-Analysis pruning ────────────────────────────────────────────────
# Drop Chromium binaries and resources. The controller overlay uses native Qt painting.
def _keep(dest: str) -> bool:
    d = dest.replace('\\', '/').lower()
    b = os.path.basename(d)

    # Chromium DLLs, packages, V8 snapshots, locales, and subprocess.
    if 'webengine' in b or 'webengine' in d:
        return False
    if b in ('icudtl.dat', 'v8_context_snapshot.bin', 'v8_context_snapshot.debug.bin'):
        return False
    if b.endswith('.pak'):
        return False

    # Qt6 on Windows resolves its ICU dependency against the system ICU. The
    # build environment also exposes Poppler's ICU DLLs, but those DLLs have
    # the same names with a different ABI and make QtWidgets fail with
    # "specified procedure not found" in the portable build. Keep them out
    # of the bundle so the normal Windows ICU is selected, as in the Python
    # installation used by PyQt6.
    if b in ('icuuc.dll', 'icuin.dll') or b.startswith('icudt'):
        return False

    # Pythonwin = the IDE delivered with pywin32, never loaded to runtime.
    if d.startswith('pythonwin/') or '/pythonwin/' in d:
        return False

    return True


a.datas    = [x for x in a.datas    if _keep(x[0])]
a.binaries = [x for x in a.binaries if _keep(x[0])]
# ─────────────────────────────────────────────────────────────────────────

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='BakkyTrack',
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
    icon=['logo.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='BakkyTrack',
)
