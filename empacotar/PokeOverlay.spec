# PyInstaller: um arquivo só, sem console. Uso: pyinstaller empacotar/PokeOverlay.spec
import sys

raiz = SPECPATH + "/.."
dados = [(raiz + "/pokeoverlay/seed/index.json", "pokeoverlay/seed"),
         (raiz + "/pokeoverlay/seed/locations.json", "pokeoverlay/seed")]
extras = []
if sys.platform == "win32":
    extras = ["winrt.windows.foundation", "winrt.windows.foundation.collections", "winrt.windows.globalization",
              "winrt.windows.graphics.imaging", "winrt.windows.media.ocr", "winrt.windows.storage.streams"]
else:
    dados.append((raiz + "/pokeoverlay/seed/tessdata", "pokeoverlay/seed/tessdata"))

a = Analysis([raiz + "/run.py"], pathex=[raiz], datas=dados, hiddenimports=extras,
             excludes=["tkinter", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "pytest"])
a.binaries = [b for b in a.binaries if not any(x in b[0].lower() for x in ("opengl32sw", "qt6pdf", "qt6quick", "qt6qml", "qt6network", "qt6virtualkeyboard"))]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="PokeOverlay", console=False, upx=False,
          icon=raiz + "/empacotar/icone.ico")
