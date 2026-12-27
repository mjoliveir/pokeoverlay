"""Gera icone.ico e icone.png a partir do mesmo desenho usado no jogo."""
import io
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
aqui = Path(__file__).parent
sys.path.insert(0, str(aqui.parent))

from PIL import Image
from PySide6.QtCore import QBuffer, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QPainter, QPixmap

from pokeoverlay.ui import tema

app = QGuiApplication([])
px = QPixmap(256, 256)
px.fill(Qt.transparent)
p = QPainter(px)
tema.bola(p, QRectF(10, 10, 236, 236), True)
p.end()
b = QBuffer()
b.open(QBuffer.WriteOnly)
px.save(b, "PNG")
im = Image.open(io.BytesIO(bytes(b.data())))
im.save(aqui / "icone.png")
im.save(aqui / "icone.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
