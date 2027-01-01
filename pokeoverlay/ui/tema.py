"""Cores, fontes e peças desenhadas. O painel é grafite e branco: só a informação tem cor (tipos, tiers, bom e ruim)."""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPainterPath, QPen, QPixmap

FUNDO, FAIXA, REALCE = QColor(31, 34, 38, 250), QColor(43, 47, 53), QColor(58, 63, 71)
CONTORNO, FUNDO_ESCURO, TINTA = QColor(74, 80, 89), QColor(21, 23, 26), QColor(23, 25, 28)
DESTAQUE = QColor(242, 243, 245)        # o que está escolhido e os botões
TEXTO, FRACO = QColor(242, 243, 245), QColor(169, 176, 186)
BOM, CERTO, MEDIO, RUIM = QColor(74, 214, 142), QColor(98, 190, 245), QColor(245, 184, 75), QColor(255, 123, 114)
BOLA = QColor(229, 72, 77)

# Todas claras, para a mesma letra escura servir em qualquer uma.
TIPOS = {"Normal": "#B9BBC0", "Fire": "#FF9055", "Water": "#6CB0FF", "Electric": "#FFD84D", "Grass": "#72D47A",
         "Ice": "#8BE3E6", "Fighting": "#F2777A", "Poison": "#C88BEA", "Ground": "#E2B27A", "Flying": "#A9C3FF",
         "Psychic": "#FF8FB8", "Bug": "#BFD350", "Rock": "#CDBB8A", "Ghost": "#A394DE", "Dragon": "#8F9BFF",
         "Dark": "#A99A93", "Steel": "#A7C0CE"}
_familia = None


def carregar_fonte(exe_do_jogo=""):
    """Usa a Noto Sans que já vem com o jogo instalado, para o painel combinar com o HUD."""
    global _familia
    base = Path(exe_do_jogo).parent if exe_do_jogo else None
    for pasta in ([base, *base.parents][:5] if base else []):
        fontes = pasta / "data/themes/default/res/fonts"
        if (fontes / "NotoSans-Medium.ttf").exists():
            QFontDatabase.addApplicationFont(str(fontes / "NotoSans-Bold.ttf"))
            i = QFontDatabase.addApplicationFont(str(fontes / "NotoSans-Medium.ttf"))
            familias = QFontDatabase.applicationFontFamilies(i)
            if familias:
                _familia = familias[0]
                return True
    return False


def fonte(px=12, negrito=False):
    f = QFont(_familia) if _familia else QFont()
    if not _familia:
        f.setFamilies(["Segoe UI", "Noto Sans", "Ubuntu", "DejaVu Sans"])
    f.setPixelSize(px)
    f.setWeight(QFont.Bold if negrito else QFont.Medium)
    return f


def cor_tipo(tipo):
    return QColor(TIPOS.get(tipo, "#888888"))


def cor_status(v):
    return BOM if v >= 90 else MEDIO if v >= 60 else RUIM


def contraste(cor):
    claro = .299 * cor.red() + .587 * cor.green() + .114 * cor.blue()
    return TINTA if claro > 138 else QColor(255, 255, 255)


def css():
    return f"""
    QWidget {{ color: {TEXTO.name()}; background: transparent; }}
    QScrollArea {{ border: 0; }}
    QScrollBar:vertical {{ width: 8px; background: transparent; margin: 2px 1px; }}
    QScrollBar::handle:vertical {{ background: {CONTORNO.name()}; border-radius: 3px; min-height: 28px; }}
    QScrollBar::handle:vertical:hover {{ background: {FRACO.name()}; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
    QLineEdit {{ background: {FUNDO_ESCURO.name()}; border: 1px solid {CONTORNO.name()}; border-radius: 6px; padding: 6px 9px;
                 selection-background-color: {CONTORNO.name()}; }}
    QLineEdit:focus {{ border-color: {DESTAQUE.name()}; }}
    QMenu {{ background: {FAIXA.name()}; border: 1px solid {CONTORNO.name()}; padding: 4px; }}
    QMenu::item {{ padding: 6px 18px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {DESTAQUE.name()}; color: {TINTA.name()}; }}
    """


def simbolo(p, r, nome, cor):
    """Ícones simples em traço, desenhados num quadrado r."""
    p.setPen(QPen(cor, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    x, y, w = r.x(), r.y(), r.width()
    P = lambda a, b: QPointF(x + a * w, y + b * w)
    if nome == "lupa":
        p.drawEllipse(P(.42, .42), .27 * w, .27 * w)
        p.drawLine(P(.62, .62), P(.84, .84))
    elif nome == "fechar":
        p.drawLine(P(.26, .26), P(.74, .74))
        p.drawLine(P(.74, .26), P(.26, .74))
    elif nome == "maximizar":
        p.drawRoundedRect(QRectF(P(.24, .24), P(.76, .76)), 1.5, 1.5)
        p.drawLine(P(.24, .33), P(.76, .33))
    elif nome == "restaurar":
        p.drawRoundedRect(QRectF(P(.2, .38), P(.62, .8)), 1.5, 1.5)
        p.drawPolyline([P(.38, .36), P(.38, .2), P(.8, .2), P(.8, .62), P(.64, .62)])
    elif nome == "seta":
        p.drawPolyline([P(.2, .5), P(.8, .5)])
        p.drawPolyline([P(.58, .28), P(.8, .5), P(.58, .72)])


def bola(p, r, acesa):
    """Marca do app: uma lente em forma de Poké Bola. Vermelha quando há batalha na tela."""
    p.setRenderHint(QPainter.Antialiasing)
    c, raio = r.center(), r.width() / 2
    traco = DESTAQUE if acesa else FRACO
    disco = QPainterPath()
    disco.addEllipse(c, raio, raio)
    p.fillPath(disco, QColor(31, 34, 38, 240))
    cima = QPainterPath()
    cima.addRect(QRectF(r.x(), r.y(), r.width(), raio))
    p.fillPath(disco.intersected(cima), BOLA if acesa else QColor(92, 97, 106))
    p.setPen(QPen(traco, max(1.6, raio * .11)))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(c, raio, raio)
    p.drawLine(QPointF(c.x() - raio, c.y()), QPointF(c.x() - raio * .34, c.y()))
    p.drawLine(QPointF(c.x() + raio * .34, c.y()), QPointF(c.x() + raio, c.y()))
    p.setBrush(DESTAQUE if acesa else TINTA)
    p.drawEllipse(c, raio * .32, raio * .32)


def icone_app():
    ic = QIcon()
    for n in (16, 24, 32, 48, 64, 128, 256):
        px = QPixmap(n, n)
        px.fill(Qt.transparent)
        p = QPainter(px)
        m = max(1, n * .06)
        bola(p, QRectF(m, m, n - 2 * m, n - 2 * m), True)
        p.end()
        ic.addPixmap(px)
    return ic
