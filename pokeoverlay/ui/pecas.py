"""Peças reutilizáveis do painel."""
from functools import lru_cache

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap, QRegion, QTextLayout, QTextOption
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLayout, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from .. import texto
from . import tema


class Fluxo(QLayout):
    """Layout que quebra linha, para listas de etiquetas."""

    def __init__(self, espaco=4):
        super().__init__()
        self._itens, self._e = [], espaco
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, i): self._itens.append(i)
    def count(self): return len(self._itens)
    def itemAt(self, i): return self._itens[i] if 0 <= i < len(self._itens) else None
    def takeAt(self, i): return self._itens.pop(i) if 0 <= i < len(self._itens) else None
    def expandingDirections(self): return Qt.Orientation(0)
    def hasHeightForWidth(self): return True
    def heightForWidth(self, w): return self._dispor(QRect(0, 0, w, 0), False)
    def sizeHint(self): return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for i in self._itens:
            s = s.expandedTo(i.minimumSize())
        return s

    def setGeometry(self, r):
        super().setGeometry(r)
        self._dispor(r, True)

    def _dispor(self, r, aplicar):
        x, y, alt = r.x(), r.y(), 0
        for i in self._itens:
            s = i.sizeHint()
            if x > r.x() and x + s.width() > r.right() + 1:
                x, y, alt = r.x(), y + alt + self._e, 0
            if aplicar:
                i.setGeometry(QRect(QPoint(x, y), s))
            x += s.width() + self._e
            alt = max(alt, s.height())
        return y + alt - r.y()


class Rotulo(QWidget):
    """Texto com quebra e altura de linha própria (a fonte do jogo tem entrelinha grande demais)."""

    def __init__(self, t, px=12, cor=None, negrito=False, quebra=True, topo=0):
        super().__init__()
        self.t, self.f, self.cor, self.quebra, self.topo = t, tema.fonte(px, negrito), QColor(cor or tema.TEXTO), quebra, topo
        self.passo = px + 6
        pol = QSizePolicy(QSizePolicy.Preferred if quebra else QSizePolicy.Fixed, QSizePolicy.Minimum)
        pol.setHeightForWidth(quebra)
        self.setSizePolicy(pol)
        self.setAccessibleName(t)

    def _linhas(self, w):
        lay = QTextLayout(self.t, self.f)
        op = QTextOption()
        op.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        lay.setTextOption(op)
        lay.beginLayout()
        out = []
        while (ln := lay.createLine()).isValid():
            ln.setLineWidth(max(20, w))
            out.append(self.t[ln.textStart():ln.textStart() + ln.textLength()].rstrip())
        lay.endLayout()
        return out

    def _largura(self): return QFontMetrics(self.f).horizontalAdvance(self.t) + 2
    def hasHeightForWidth(self): return self.quebra
    def heightForWidth(self, w): return self.passo * len(self._linhas(w)) + self.topo
    def sizeHint(self): return QSize(self._largura(), self.passo + self.topo)
    def minimumSizeHint(self): return QSize(20 if self.quebra else self._largura(), self.passo + self.topo)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(self.f)
        p.setPen(self.cor)
        for i, ln in enumerate(self._linhas(self.width()) if self.quebra else [self.t]):
            p.drawText(QRect(0, self.topo + i * self.passo, self.width() + 4, self.passo), Qt.AlignVCenter, ln)


rotulo = Rotulo


class Elo(Rotulo):
    """Texto que abre outra página."""
    clicado = Signal()

    def __init__(self, t, px=12):
        super().__init__(f"{t}  ›", px, None, True)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicado.emit()

    def enterEvent(self, _):
        self.cor = QColor(tema.OURO)
        self.update()

    def leaveEvent(self, _):
        self.cor = QColor(tema.TEXTO)
        self.update()


class Etiqueta(QWidget):
    """Etiqueta de tipo, com multiplicador opcional: [Pedra 4×]."""

    def __init__(self, tipo, sufixo=""):
        super().__init__()
        self.cor, self.t, self.s = tema.cor_tipo(tipo), texto.TIPO.get(tipo, tipo), sufixo
        self.f, self.fb = tema.fonte(11, True), tema.fonte(11, True)
        m = QFontMetrics(self.f)
        self.lt = m.horizontalAdvance(self.t) + 14
        self.ls = m.horizontalAdvance(sufixo) + 10 if sufixo else 0
        self.setFixedSize(self.lt + self.ls, 20)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        forma = QPainterPath()
        forma.addRoundedRect(QRectF(self.rect()), 5, 5)
        p.setClipPath(forma)
        p.fillRect(self.rect(), self.cor)
        p.setFont(self.f)
        p.setPen(tema.contraste(self.cor))
        p.drawText(QRect(0, 0, self.lt, 20), Qt.AlignCenter, self.t)
        if self.s:
            p.fillRect(QRect(self.lt, 0, self.ls, 20), QColor(17, 18, 29))
            p.setPen(tema.TEXTO)
            p.drawText(QRect(self.lt, 0, self.ls, 20), Qt.AlignCenter, self.s)


def etiquetas(pares):
    w = QWidget()
    fl = Fluxo()
    for t, s in pares:
        fl.addWidget(Etiqueta(t, s))
    w.setLayout(fl)
    pol = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    pol.setHeightForWidth(True)
    w.setSizePolicy(pol)
    return w


def linha(nome, conteudo, largura=78):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(6)
    texto_ = isinstance(conteudo, (str, Rotulo))
    r = rotulo(nome, 12, tema.FRACO, topo=0 if texto_ else 1)
    r.setFixedWidth(largura)
    h.addWidget(r, 0, Qt.AlignTop)
    h.addWidget(rotulo(conteudo) if isinstance(conteudo, str) else conteudo, 1)
    pol = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    pol.setHeightForWidth(True)
    w.setSizePolicy(pol)
    return w


class Barras(QWidget):
    """Status base com barra; marca em dourado o valor do outro Pokémon para comparar."""

    def __init__(self, stats, outros=None):
        super().__init__()
        self.s, self.o = stats, outros
        self.setFixedHeight(18 * 6 + 20)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x0, w = 114, self.width() - 114
        for i, v in enumerate(self.s):
            y = i * 18
            p.setFont(tema.fonte(12))
            p.setPen(tema.FRACO)
            p.drawText(QRect(0, y, 78, 18), Qt.AlignVCenter, texto.STATUS[i])
            p.setFont(tema.fonte(12, True))
            p.setPen(tema.TEXTO)
            p.drawText(QRect(74, y, 32, 18), Qt.AlignVCenter | Qt.AlignRight, str(v))
            p.setPen(Qt.NoPen)
            p.setBrush(tema.REALCE)
            p.drawRoundedRect(QRectF(x0, y + 6, w, 7), 3, 3)
            p.setBrush(QColor.fromHsv(int(min(v, 150) / 150 * 135), 150, 215))
            p.drawRoundedRect(QRectF(x0, y + 6, max(5, w * min(v, 200) / 200), 7), 3, 3)
            if self.o:
                p.fillRect(QRectF(x0 + w * min(self.o[i], 200) / 200 - 1, y + 3, 2, 13), tema.OURO)
        y = 6 * 18 + 2
        p.setFont(tema.fonte(12))
        p.setPen(tema.FRACO)
        p.drawText(QRect(0, y, 78, 18), Qt.AlignVCenter, "Total")
        p.setFont(tema.fonte(12, True))
        p.setPen(tema.TEXTO)
        p.drawText(QRect(74, y, 32, 18), Qt.AlignVCenter | Qt.AlignRight, str(sum(self.s)))


class Golpes(QWidget):
    """Tabela de golpes pintada direto, para listas longas rolarem leves."""
    ALT = 22
    clicado = Signal(str)       # nome do golpe

    def __init__(self, linhas, contra=None, proprios=()):
        super().__init__()
        self.sobre = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        from ..pokedb import CHART, effectiveness
        self.l, self.proprios = [], proprios
        for r in linhas:
            m = effectiveness(r[2], contra) if contra and r[3] != "status" and r[2] in CHART else None
            self.l.append((r, m))
        self.contra = bool(contra)
        self.setFixedHeight(self.ALT * (len(linhas) + 1))

    def _linha(self, e):
        i = int(e.position().y()) // self.ALT - 1
        return i if 0 <= i < len(self.l) else -1

    def mouseMoveEvent(self, e):
        if self._linha(e) != self.sobre:
            self.sobre = self._linha(e)
            self.update()

    def leaveEvent(self, _):
        self.sobre = -1
        self.update()

    def mouseReleaseEvent(self, e):
        i = self._linha(e)
        if e.button() == Qt.LeftButton and i >= 0:
            self.clicado.emit(self.l[i][0][1])

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, A = self.width() - 6, self.ALT
        cols = [("Contra", 40)] if self.contra else []
        cols = [("Pod.", 28), ("Prec.", 32)] + cols
        xs, x = [], W
        for nome, w in reversed(cols):
            x -= w
            xs.insert(0, (nome, x, w))
        xcat = x - 26
        xtipo = xcat - 58
        com_prefixo = any(r[0] for r, _ in self.l)
        xnome = (40 if any(len(r[0]) > 3 for r, _ in self.l) else 27) if com_prefixo else 6
        p.setFont(tema.fonte(10))
        p.setPen(tema.FRACO)
        for nome, cx, w in xs:
            p.drawText(QRect(cx, 0, w, A), Qt.AlignVCenter | Qt.AlignRight, nome)
        p.drawText(QRect(xnome, 0, 100, A), Qt.AlignVCenter, "Golpe")
        fm = QFontMetrics(tema.fonte(12))
        ini = max(0, ev.rect().top() // A - 1)
        for i, (r, m) in list(enumerate(self.l))[ini:ev.rect().bottom() // A + 1]:
            y = (i + 1) * A
            if i % 2 == 0 or i == self.sobre:
                p.setPen(Qt.NoPen)
                p.setBrush(tema.REALCE if i == self.sobre else tema.FAIXA)
                p.drawRoundedRect(QRectF(0, y, W + 6, A), 4, 4)
            p.setFont(tema.fonte(11))
            p.setPen(tema.FRACO)
            if com_prefixo:
                p.drawText(QRect(6, y, xnome - 8, A), Qt.AlignVCenter, r[0])
            p.setFont(tema.fonte(12, r[2] in self.proprios and r[3] != "status"))
            p.setPen(tema.TEXTO)
            p.drawText(QRect(xnome, y, xtipo - xnome - 6, A), Qt.AlignVCenter,
                       fm.elidedText(r[1], Qt.ElideRight, xtipo - xnome - 8))
            cor = tema.cor_tipo(r[2])
            p.setPen(Qt.NoPen)
            p.setBrush(cor)
            p.drawRoundedRect(QRectF(xtipo, y + 3, 56, A - 6), 4, 4)
            p.setFont(tema.fonte(10, True))
            p.setPen(tema.contraste(cor))
            p.drawText(QRect(xtipo, y + 3, 56, A - 6), Qt.AlignCenter, texto.TIPO.get(r[2], r[2]))
            p.setFont(tema.fonte(10))
            p.setPen(tema.FRACO)
            p.drawText(QRect(xcat, y, 26, A), Qt.AlignCenter, texto.CATEGORIA.get(r[3], ""))
            p.setFont(tema.fonte(12))
            p.setPen(tema.TEXTO)
            for (_, cx, w), v in zip(xs, r[4:6]):
                p.drawText(QRect(cx, y, w, A), Qt.AlignVCenter | Qt.AlignRight, v)
            if m is not None:
                p.setFont(tema.fonte(12, m != 1))
                p.setPen(tema.BOM if m > 1 else tema.RUIM if m < 1 else tema.FRACO)
                p.drawText(QRect(xs[-1][1], y, xs[-1][2], A), Qt.AlignVCenter | Qt.AlignRight, texto.vezes(m))


class BotaoIcone(QAbstractButton):
    def __init__(self, nome, dica):
        super().__init__()
        self.nome = nome
        self.setToolTip(dica)
        self.setAccessibleName(dica)
        self.setFixedSize(27, 27)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.underMouse() or self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(tema.REALCE)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
        tema.simbolo(p, QRectF(3.5, 3.5, 20, 20), self.nome, tema.OURO if self.isChecked() else tema.TEXTO)

    def enterEvent(self, _): self.update()
    def leaveEvent(self, _): self.update()


class Opcao(QAbstractButton):
    """Aba de texto (sublinhada) ou filtro (pílula)."""

    def __init__(self, t, pilula=False, marca=False, forte=False):
        super().__init__()
        self.setText(t)
        self.pilula, self.marca = pilula, marca
        self.forte = forte          # botão de ação, em vez de opção que fica marcada
        self.setCheckable(not forte)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedHeight(28 if forte else 24 if pilula else 28)

    def sizeHint(self):
        w = QFontMetrics(tema.fonte(12, True)).horizontalAdvance(self.text())
        return QSize(w + (24 if self.forte else 18 if self.pilula else 6) + (10 if self.marca else 0), self.height())

    def minimumSizeHint(self): return self.sizeHint()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked() or self.forte
        r = QRectF(self.rect())
        if self.pilula:
            p.setPen(Qt.NoPen)
            p.setBrush((tema.OURO.lighter(112) if self.forte and self.underMouse() else tema.OURO) if on else
                       tema.REALCE if self.underMouse() else tema.FAIXA)
            p.drawRoundedRect(r.adjusted(0, 1, 0, -1), 6, 6)
        elif on:
            p.fillRect(QRectF(2, r.height() - 3, r.width() - 4, 2), tema.OURO)
        cor = QColor(24, 25, 40) if on and self.pilula else tema.TEXTO if on or self.underMouse() else tema.FRACO
        area = self.rect()
        if self.marca:
            p.setPen(Qt.NoPen)
            p.setBrush(cor if on else tema.OURO)
            p.drawEllipse(QRectF(8, r.height() / 2 - 2.5, 5, 5))
            area = area.adjusted(10, 0, 0, 0)
        p.setFont(tema.fonte(12, on))
        p.setPen(cor)
        p.drawText(area, Qt.AlignCenter, self.text())

    def enterEvent(self, _): self.update()
    def leaveEvent(self, _): self.update()


def _sem_borda(arq):
    px = QPixmap(arq)
    if px.isNull():
        return px
    r = QRegion(px.mask()).boundingRect() if px.hasAlphaChannel() else px.rect()
    return px.copy(r) if not r.isEmpty() else px


@lru_cache(maxsize=700)
def _miniatura(arq, _data, lado):
    """Desenho pequeno, para listas com muitos Pokémon: as fotos grandes de todos eles ocupariam memória demais."""
    px = _sem_borda(arq)
    if px.width() > lado or px.height() > lado:
        px = px.scaled(lado, lado, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return px


@lru_cache(maxsize=128)
def _foto(arq, _data):
    """Desenho sem a borda vazia e ampliado em blocos inteiros, para continuar nítido em qualquer tamanho."""
    px = _sem_borda(arq)
    if px.isNull():
        return px
    return px.scaled(px.width() * 4, px.height() * 4, Qt.KeepAspectRatio, Qt.FastTransformation)


def foto(sprite):
    return _foto(str(sprite), sprite.stat().st_mtime) if sprite and sprite.exists() else QPixmap()


def pintar_foto(p, px, area):
    if px.isNull():
        return
    k = min(area.width() / px.width(), area.height() / px.height(), .8)      # no máximo 3,2x o desenho original
    w, h = px.width() * k, px.height() * k
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawPixmap(QRectF(area.center().x() - w / 2, area.center().y() - h / 2, w, h), px, QRectF(px.rect()))


class Foto(QWidget):
    """O Pokémon em tamanho grande, no alto da ficha."""

    def __init__(self, sprite, lado=118):
        super().__init__()
        self.px = foto(sprite)
        self.setFixedSize(lado, lado)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(tema.FAIXA)
        p.drawRoundedRect(QRectF(self.rect()), 9, 9)
        pintar_foto(p, self.px, QRectF(self.rect()).adjusted(6, 6, -6, -6))


class Selo(QWidget):
    """Tier em destaque, com o veredito ao lado: [UU] Compensa."""

    def __init__(self, tier, veredito, cor):
        super().__init__()
        self.t, self.v, self.cor = tier, veredito, cor
        self.ft, self.fv = tema.fonte(15, True), tema.fonte(13, True)
        self.lt = max(30, QFontMetrics(self.ft).horizontalAdvance(tier) + 16) if tier else 0
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName(f"Tier {tier}: {veredito}" if tier else veredito)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.t:
            p.setPen(Qt.NoPen)
            p.setBrush(self.cor)
            p.drawRoundedRect(QRectF(0, 0, self.lt, 28), 6, 6)
            p.setFont(self.ft)
            p.setPen(tema.contraste(self.cor))
            p.drawText(QRect(0, 0, self.lt, 28), Qt.AlignCenter, self.t)
        x = self.lt + 8 if self.t else 0
        self.fv = next((f for f in (tema.fonte(n, True) for n in (13, 12, 11, 10))
                        if QFontMetrics(f).horizontalAdvance(self.v) <= self.width() - x), tema.fonte(10, True))
        p.setFont(self.fv)
        p.setPen(self.cor)
        p.drawText(QRect(x, 0, self.width() - x, 28), Qt.AlignVCenter,
                   QFontMetrics(self.fv).elidedText(self.v, Qt.ElideRight, self.width() - x))


class Grade(QWidget):
    """Pokémon de um tier em quadros, pintados direto. Só pede o desenho de quem está à vista."""
    clicado = Signal(int)
    falta = Signal(int)         # desenho que ainda não foi baixado

    def __init__(self, quem, caminho):
        super().__init__()
        self.quem, self.caminho, self.sobre = quem, caminho, -1      # quem: [(número, nome, tipos)]
        self.setMouseTracking(True)
        pol = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        pol.setHeightForWidth(True)
        self.setSizePolicy(pol)

    def _medidas(self, w):
        """(colunas, largura do quadro, altura do quadro, lado do desenho)"""
        base, desenho = (100, 72) if w >= 700 else (74, 52)
        n = max(1, w // base)
        return n, w / n, desenho + 29, desenho

    def hasHeightForWidth(self): return True

    def heightForWidth(self, w):
        n, _, alto, _ = self._medidas(w)
        return -(-len(self.quem) // n) * alto

    def sizeHint(self): return QSize(300, self.heightForWidth(300))
    def minimumSizeHint(self): return QSize(80, 80)

    def quadro(self, i):
        n, w, alto, _ = self._medidas(self.width())
        return QRectF(i % n * w, i // n * alto, w, alto).adjusted(2, 2, -2, -2)

    def _em(self, p):
        n, w, alto, _ = self._medidas(self.width())
        i = int(p.y() // alto) * n + min(n - 1, int(p.x() // w))
        return i if 0 <= i < len(self.quem) and self.quadro(i).contains(p) else -1

    def _passar(self, i):
        if i != self.sobre:
            self.sobre = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)
            self.update()

    def mouseMoveEvent(self, e): self._passar(self._em(e.position()))
    def leaveEvent(self, _): self._passar(-1)

    def mouseReleaseEvent(self, e):
        i = self._em(e.position())
        if e.button() == Qt.LeftButton and i >= 0:
            self.clicado.emit(self.quem[i][0])

    def event(self, e):
        if e.type() == QEvent.ToolTip:
            i = self._em(e.position() if hasattr(e, "position") else QRectF(e.pos(), QSize(0, 0)).topLeft())
            if i >= 0:
                _, nome, tipos = self.quem[i]
                QToolTip.showText(e.globalPos(), f"{nome}: {' e '.join(texto.TIPO[t] for t in tipos)}", self)
            else:
                QToolTip.hideText()
            return True
        return super().event(e)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        n, _, alto, desenho = self._medidas(self.width())
        k = self.devicePixelRatioF()
        for i in range(max(0, ev.rect().top() // alto * n), min(len(self.quem), (ev.rect().bottom() // alto + 1) * n)):
            pid, nome, tipos = self.quem[i]
            q = self.quadro(i)
            p.setPen(Qt.NoPen)
            p.setBrush(tema.REALCE if i == self.sobre else tema.FAIXA)
            p.drawRoundedRect(q, 7, 7)
            arq = self.caminho(pid)
            if arq.exists():
                px = _miniatura(str(arq), arq.stat().st_mtime, round(desenho * k))
                e = min(1, desenho * k / max(1, px.width(), px.height())) / k if k > 1 else 1
                w, h = px.width() * e, px.height() * e
                p.drawPixmap(QRectF(q.center().x() - w / 2, q.top() + 2 + (desenho - h) / 2, w, h), px, QRectF(px.rect()))
            else:
                self.falta.emit(pid)
            t = next((t for t in (11, 10, 9) if QFontMetrics(tema.fonte(t, True)).horizontalAdvance(nome) <= q.width() - 4), 9)
            p.setFont(tema.fonte(t, True))
            p.setPen(tema.TEXTO)
            p.drawText(QRectF(q.left() + 2, q.top() + desenho + 2, q.width() - 4, 15), Qt.AlignCenter,
                       QFontMetrics(p.font()).elidedText(nome, Qt.ElideRight, int(q.width()) - 4))
            larg = 16                       # as cores dos tipos; os nomes deles aparecem ao parar o mouse
            x = q.center().x() - (larg * len(tipos) + 3 * (len(tipos) - 1)) / 2
            for tipo in tipos:
                p.setPen(Qt.NoPen)
                p.setBrush(tema.cor_tipo(tipo))
                p.drawRoundedRect(QRectF(x, q.bottom() - 6, larg, 3.5), 1.7, 1.7)
                x += larg + 3


class Lutador(QAbstractButton):
    """Botão do topo com um Pokémon da batalha: desenho, nome e nível."""
    ALT, ESTREITO = 68, 122

    def __init__(self, titulo, nome, detalhe, sprite, cor):
        super().__init__()
        self.titulo, self.nome, self.detalhe, self.cor = titulo, nome, detalhe, cor
        self.px = foto(sprite)
        self.com_desenho = bool(sprite)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedHeight(self.ALT)
        self.setMinimumWidth(56)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(f"{titulo}: {nome} {detalhe}".strip())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on, W = self.isChecked(), self.width()
        p.setPen(QPen(tema.OURO if on else QColor(0, 0, 0, 0), 1.2))
        p.setBrush(tema.REALCE if on or self.underMouse() else tema.FAIXA)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 7, 7)
        estreito = W < self.ESTREITO
        pintar_foto(p, self.px, QRectF(4, 4, W - 8, 47) if estreito else QRectF(5, 5, 58, 58))
        if estreito and not self.com_desenho:       # página de golpe, item...: o nome no lugar do desenho
            for t, y, px, cor in ((self.titulo, 17, 10, self.cor), (self.nome, 33, 11, tema.TEXTO)):
                f = tema.fonte(px, px == 11)
                p.setFont(f)
                p.setPen(cor)
                p.drawText(QRect(4, y, W - 8, 16), Qt.AlignCenter, QFontMetrics(f).elidedText(t, Qt.ElideRight, W - 8))
            return
        if estreito:
            p.setFont(tema.fonte(10, True))
            p.setPen(self.cor)
            p.drawText(QRect(0, 52, W, 13), Qt.AlignCenter, self.detalhe or self.nome)
            return
        x = 10 if self.px.isNull() and not self.com_desenho else 68
        p.setFont(tema.fonte(10))
        p.setPen(self.cor)
        fm = QFontMetrics(tema.fonte(10))
        cab = f"{self.titulo}  {self.detalhe}" if self.detalhe else self.titulo
        if fm.horizontalAdvance(cab) > W - x - 4:      # sem espaço, o nível importa mais que o título
            cab = self.detalhe or self.titulo
        p.drawText(QRect(x, 17, W - x - 4, 14), Qt.AlignVCenter, fm.elidedText(cab, Qt.ElideRight, W - x - 6))
        px = 13
        while px > 10 and QFontMetrics(tema.fonte(px, True)).horizontalAdvance(self.nome) > W - x - 6:
            px -= 1
        f = tema.fonte(px, True)
        p.setFont(f)
        p.setPen(tema.TEXTO)
        p.drawText(QRect(x, 32, W - x - 4, 18), Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(self.nome, Qt.ElideRight, W - x - 6))

    def enterEvent(self, _): self.update()
    def leaveEvent(self, _): self.update()


class Item(QAbstractButton):
    """Linha clicável de lista: nome à esquerda, tipos à direita."""

    def __init__(self, esquerda, tipos=(), sprite=None, detalhe=""):
        super().__init__()
        self.e, self.d = esquerda, detalhe
        self.px = foto(sprite)
        self.com_sprite = sprite is not None
        self.setFixedHeight(66 if self.com_sprite else 42 if detalhe else 32)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 0, 8, 0)
        h.setSpacing(4)
        h.addStretch(1)
        for t in tipos:
            e = Etiqueta(t)
            e.setAttribute(Qt.WA_TransparentForMouseEvents)
            h.addWidget(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(tema.REALCE if self.underMouse() else tema.FAIXA)
        p.drawRoundedRect(QRectF(self.rect()), 6, 6)
        x, A = 10, self.height()
        if self.com_sprite:
            pintar_foto(p, self.px, QRectF(6, 4, 58, 58))
            x = 74
        p.setPen(tema.TEXTO)
        p.setFont(tema.fonte(13, True))
        if self.d:
            p.drawText(QRect(x, A // 2 - 16, self.width() - x, 17), Qt.AlignVCenter, self.e)
            p.setFont(tema.fonte(11))
            p.setPen(tema.FRACO)
            fm = QFontMetrics(tema.fonte(11))
            p.drawText(QRect(x, A // 2, self.width() - x - 6, 16), Qt.AlignVCenter,
                       fm.elidedText(self.d, Qt.ElideRight, self.width() - x - 8))
        else:
            p.drawText(QRect(x, 0, self.width() - x, A), Qt.AlignVCenter, self.e)

    def enterEvent(self, _): self.update()
    def leaveEvent(self, _): self.update()


def coluna(espaco=6):
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(espaco)
    return w, v
