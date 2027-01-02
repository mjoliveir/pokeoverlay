"""Junta tudo: vigia a janela do jogo, lê a tela em segundo plano e mostra o ícone e o painel."""
import json
import logging
import os
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QLockFile, QObject, QRect, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon, QWidget

from . import system, texto
from .batalha import Batalha, Regiao, chave_apelido
from .equipe import Equipe
from .pokedb import CACHE, PokeDB, motivo
from .ui import tema
from .ui.painel import JANELA, MIN_H, MIN_W, Painel
from .vision import Reader

log = logging.getLogger("pokeoverlay")
FOLGA = 6               # em volta do painel maximizado, para se ver que o jogo continua atrás


class Preferencias:
    def __init__(self, arquivo=CACHE / "config.json"):
        self.arquivo = arquivo
        self.d = {"ancora": None, "tamanho": None, "maximizado": False, "apelidos": {}, "regiao": "hoenn", "time": None,
                  "time_tier": "OU", "regioes": None}
        try:
            self.d.update(json.loads(arquivo.read_text("utf8")))
        except (OSError, ValueError):
            pass

    def __getitem__(self, k): return self.d[k]

    def __setitem__(self, k, v):
        self.d[k] = v
        self.salvar()

    def salvar(self):
        try:
            tmp = self.arquivo.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), "utf8")
            os.replace(tmp, self.arquivo)
        except OSError:
            log.exception("não deu para salvar as preferências")


class Vigia(QThread):
    """Captura e lê a janela do jogo fora da thread da interface."""
    leitura = Signal(list, list)
    regiao = Signal(object, str)
    equipe = Signal(list)
    falha = Signal(str)

    def __init__(self, reader):
        super().__init__()
        self.reader, self.time, self.hwnd = reader, Equipe(), None
        self.ligado, self.rapido, self._fim = False, False, False

    def run(self):
        ultima_regiao, ultima_equipe, erros = 0.0, 0.0, 0
        while not self._fim:
            t = time.monotonic()
            if self.ligado and self.hwnd:
                try:
                    a = system.capture(self.hwnd)
                    if a is not None:
                        adv, meus = self.reader.battle(a)
                        self.leitura.emit(adv, meus)
                        if t - ultima_equipe > 2:
                            ultima_equipe = t
                            if self.time.atualizar(a):
                                self.equipe.emit(list(self.time.atual))
                        if t - ultima_regiao > 4:
                            ultima_regiao = t
                            regs, nome = self.reader.region(a)
                            if regs:
                                self.regiao.emit(regs, nome)
                    erros = 0
                except Exception as e:
                    erros += 1
                    if erros == 3:       # um erro isolado pode ser só a janela mudando de tamanho
                        log.error("leitura da tela falhou\n%s", traceback.format_exc())
                        self.falha.emit(str(e))
            espera = (.7 if self.rapido else 1.5) - (time.monotonic() - t)
            fim = time.monotonic() + max(.15, espera)
            rapido = self.rapido
            while time.monotonic() < fim and not self._fim and rapido == self.rapido:
                self.msleep(50)

    def parar(self):
        self._fim = True


class Icone(QWidget):
    clicado = Signal()
    movido = Signal()
    LADO = 40

    def __init__(self, menu):
        super().__init__(None, JANELA)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("PokeMMO Helper")
        self.setFixedSize(self.LADO, self.LADO)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Abrir o PokeMMO Helper. Arraste para mudar de lugar.")
        self.menu, self.batalha, self._a = menu, False, None

    @property
    def arrastando(self): return bool(self._a and self._a[2])

    def acender(self, sim):
        if sim != self.batalha:
            self.batalha = sim
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        if not (self.batalha or self.underMouse()):
            p.setOpacity(.78)
        m = 3 if self.underMouse() else 5
        tema.bola(p, QRectF(m, m, self.LADO - 2 * m, self.LADO - 2 * m), self.batalha)

    def enterEvent(self, _): self.update()
    def leaveEvent(self, _): self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._a = (e.globalPosition().toPoint(), self.pos(), False)
        elif e.button() == Qt.RightButton:
            self.menu.popup(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self._a:
            d = e.globalPosition().toPoint() - self._a[0]
            if self._a[2] or d.manhattanLength() > 6:
                self._a = (self._a[0], self._a[1], True)
                self.move(self._a[1] + d)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._a:
            moveu, self._a = self._a[2], None
            (self.movido if moveu else self.clicado).emit()


class Pontes(QObject):
    dados = Signal(object, str)
    rede = Signal(str)          # por que os downloads não funcionam, ou "" quando um deu certo


class Overlay(QObject):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.db, self.prefs = PokeDB(), Preferencias()
        self.hwnd, self.rect, self.aberto = None, None, False
        self._proxima_busca, self._ja_teve_jogo, self._no_topo = 0.0, False, 0.0
        self.reg = Regiao(self.prefs["regiao"])
        self.pontes = Pontes()
        self.site, self.imgs = ThreadPoolExecutor(1), ThreadPoolExecutor(2)
        self.pedidos, self._falhou = set(), {}
        self._sem_desenho, self._sem_rede = set(), False

        self.menu = QMenu()
        self.menu.setStyleSheet(tema.css())
        self.menu.addAction("Voltar à posição original", self.posicao_original)
        self.menu.addAction("Sair do PokeMMO Helper", self.sair)
        self.icone = Icone(self.menu)
        self.painel = Painel(self.db, self.prefs)
        self.painel.batalha = Batalha(self.prefs["apelidos"])
        self.painel.regiao = self.reg.atual
        self.icone.clicado.connect(lambda: self.abrir(True))
        self.icone.movido.connect(lambda: self._guardar(self.icone))
        self.painel.movido.connect(lambda: self._guardar(self.painel))
        self.painel.fechar.connect(lambda: self.abrir(False))
        self.painel.maximizar.connect(self.maximizar)
        self.painel.pedir.connect(self.pedir)
        self.painel.pedir_sprite.connect(self.pedir_sprite)
        self.painel.apelido.connect(self.guardar_apelido)
        self.painel.devolver_foco.connect(lambda: self.hwnd and system.give_focus(self.hwnd))
        self.painel.tentar.connect(self.tentar_de_novo)
        self.pontes.dados.connect(self._chegou)
        self.pontes.rede.connect(self._rede)

        self.tray = QSystemTrayIcon(app.windowIcon())
        self.tray.setToolTip("PokeMMO Helper: esperando o PokeMMO")
        self.tray.setContextMenu(self.menu)
        self.tray.show()

        self.vigia = Vigia(Reader(self.db))
        self.vigia.leitura.connect(self._leitura)
        self.vigia.regiao.connect(self._regiao)
        self.vigia.equipe.connect(self.painel.receber_equipe)
        self.vigia.falha.connect(self._falha)
        self.vigia.start(QThread.LowPriority)
        self.relogio = QTimer(self)
        self.relogio.timeout.connect(self.seguir)
        self.relogio.start(120)
        self.seguir()
        if not self.hwnd:
            self.tray.showMessage("PokeMMO Helper", "Pronto. Abra o PokeMMO e o ícone aparece dentro do jogo.",
                                  app.windowIcon(), 5000)

    # ------------------------------------------------------------ janela do jogo
    @staticmethod
    def _logico(rect):
        """Pixels físicos da tela -> coordenadas do Qt."""
        x, y, w, h = rect
        for s in QGuiApplication.screens():
            g, k = s.geometry(), s.devicePixelRatio()
            if g.x() <= x + w // 2 < g.x() + g.width() * k and g.y() <= y + h // 2 < g.y() + g.height() * k:
                return QRect(round(g.x() + (x - g.x()) / k), round(g.y() + (y - g.y()) / k), round(w / k), round(h / k))
        return QRect(x, y, w, h)

    def seguir(self):
        agora = time.monotonic()
        fisico = system.client_rect(self.hwnd) if self.hwnd else None
        if not fisico and agora >= self._proxima_busca:
            self._proxima_busca = agora + 1.5
            self.hwnd, exe = system.find_game()
            if self.hwnd:
                fisico = system.client_rect(self.hwnd)
                if not self._ja_teve_jogo:
                    self._ja_teve_jogo = True
                    if tema.carregar_fonte(exe):
                        self.painel.setFont(tema.fonte())
                        self.painel.campo.setFont(tema.fonte(13))
                        self.painel._assinatura = None
                        self.painel.redesenhar()
        frente = system.foreground()
        nossa = frente in (int(self.painel.winId()), int(self.icone.winId())) or self.menu.isVisible()
        ver = bool(fisico) and (frente == self.hwnd or nossa)
        self.vigia.hwnd, self.vigia.ligado, self.vigia.rapido = self.hwnd, ver, self.aberto
        self.tray.setToolTip("PokeMMO Helper" if self.hwnd else "PokeMMO Helper: esperando o PokeMMO")
        if ver:
            r = self._logico(fisico)
            if r != self.rect:
                self.rect = r
                self._posicionar()
        mudou = False
        for w, on in ((self.painel, ver and self.aberto), (self.icone, ver and not self.aberto)):
            if w.isVisible() != on:
                w.setVisible(on)
                mudou = True
                if on:
                    system.accept_focus(w, False)
                    self._posicionar()
        if ver and (mudou or agora - self._no_topo > 2):
            self._no_topo = agora
            system.keep_on_top(self.painel if self.aberto else self.icone)

    # ------------------------------------------------------------ posição
    # A âncora é o canto de cima do ícone/painel, em fração da janela do jogo, e do lado em que ele está.
    def _ancora(self):
        a = self.prefs["ancora"]
        if a:
            return a["lado"], round(a["x"] * self.rect.width()), round(a["y"] * self.rect.height())
        # O quadro da batalha ocupa 70% da janela a partir de 50 px do topo, e a placa do jogador termina 195 px
        # antes do fim dele. Dali para baixo, à direita, fica livre: longe dos botões, do chat e da equipe.
        return "d", 78, round(50 + self.rect.height() * .7 - 195)

    def _tamanho(self, y):
        r = self.rect
        if t := self.prefs["tamanho"]:
            w, h = t
        else:
            w, h = 348, max(MIN_H, min(520, r.height() - 62 - y))
        return max(MIN_W, min(w, r.width() - 16)), max(MIN_H, min(h, r.height() - 16))

    def _posicionar(self):
        if not self.rect or self.painel.arrastando or self.icone.arrastando:
            return
        r = self.rect
        lado, dx, y = self._ancora()
        w, h = self._tamanho(y)
        cheio = self.prefs["maximizado"]
        if cheio:
            w, h = max(MIN_W, r.width() - 2 * FOLGA), max(MIN_H, r.height() - 2 * FOLGA)
        if cheio != self.painel.maximizado:
            self.painel.marcar_maximizado(cheio)
        if (self.painel.width(), self.painel.height()) != (w, h):
            self.painel.resize(w, h)
        if cheio:
            self.painel.move(r.x() + FOLGA, r.y() + FOLGA)
        for j, jw, jh in ((self.painel, w, h), (self.icone, Icone.LADO, Icone.LADO))[cheio:]:
            x = dx if lado == "e" else r.width() - dx - jw
            j.move(r.x() + max(2, min(x, r.width() - jw - 2)), r.y() + max(2, min(y, r.height() - jh - 2)))

    def _guardar(self, janela):
        if not self.rect:
            return
        r, g = self.rect, janela.geometry()
        if janela is self.painel:       # guarda também ao arrastar, para o painel não mudar de tamanho ao ser solto
            self.prefs.d["tamanho"] = [g.width(), g.height()]
        lado = "e" if g.center().x() <= r.center().x() else "d"
        dx = g.x() - r.x() if lado == "e" else r.right() + 1 - g.right() - 1
        self.prefs["ancora"] = {"lado": lado, "x": max(0, dx) / r.width(), "y": max(0, g.y() - r.y()) / r.height()}
        self._posicionar()

    def posicao_original(self):
        self.prefs.d.update(ancora=None, tamanho=None, maximizado=False)
        self.prefs.salvar()
        if self.rect:
            self._posicionar()

    def maximizar(self, sim):
        """Ocupa a janela do jogo; o lugar e o tamanho de antes continuam guardados para a volta."""
        self.prefs["maximizado"] = sim
        self._posicionar()

    def abrir(self, sim):
        if not sim and self.painel.buscando:
            self.painel.abrir_busca(False)
        self.aberto = sim
        self.seguir()

    # ------------------------------------------------------------ leituras
    def _leitura(self, adv, meus):
        b = self.painel.batalha
        ativa = b.ativa
        nova = b.atualizar(adv, meus)
        self.icone.acender(b.ativa)
        if adv or meus:
            self.painel.receber(nova)
        elif ativa != b.ativa:
            self.painel.redesenhar()

    def _regiao(self, regs, nome):
        if self.reg.atualizar(regs, nome):
            self.painel.mudar_regiao(self.reg.atual)
            self.painel.local_atual = self.reg.local
            if self.prefs["regiao"] != self.reg.atual:
                self.prefs["regiao"] = self.reg.atual
            self.painel.redesenhar()

    def _falha(self, msg):
        self.tray.showMessage("PokeMMO Helper não conseguiu ler a tela", msg, QSystemTrayIcon.Warning, 8000)

    # ------------------------------------------------------------ dados
    def pedir(self, pid):
        if self.db.completo(pid) or pid in self.pedidos:
            return
        if time.monotonic() - self._falhou.get(pid, -99) < 15 and pid in self.painel.erros:
            return
        self.pedidos.add(pid)

        def tarefa():
            try:
                self.db.fetch(pid, lambda: self.pontes.dados.emit(pid, ""))
                erro = ""
                self.pontes.rede.emit("")
            except Exception as e:
                erro = self._anotar("página", pid, e)
            self.pedidos.discard(pid)
            if erro:
                self._falhou[pid] = time.monotonic()
            self.pontes.dados.emit(pid, erro)
        self.site.submit(tarefa)

    def pedir_sprite(self, pid):
        k = ("img", pid)
        if k in self.pedidos:       # também evita insistir num desenho que falhou
            return
        self.pedidos.add(k)

        def tarefa():
            try:
                self.db.fetch_sprite(pid)
                self.pontes.dados.emit(-pid, "")
                self.pontes.rede.emit("")
            except Exception as e:
                self._sem_desenho.add(k)
                self._anotar("desenho", pid, e)
        self.imgs.submit(tarefa)

    def _anotar(self, o_que, pid, e):
        """Registra o erro e devolve a explicação. Sem conexão tudo falha junto: só o primeiro vai também para o terminal."""
        texto_erro, rede = motivo(e)
        log.log(logging.INFO if rede and self._sem_rede else logging.WARNING, "%s %s: %r", o_que, pid, e)
        if rede:
            self._sem_rede = True
            self.pontes.rede.emit(texto_erro)
        return texto_erro

    def _rede(self, aviso):
        voltou = not aviso and self.painel.sem_rede
        if not aviso:
            self._sem_rede = False
        self.painel.avisar(aviso)
        if voltou:
            self.tentar_de_novo()

    def tentar_de_novo(self):
        """Pede outra vez tudo o que falhou e ainda está à vista."""
        self.pedidos -= self._sem_desenho
        self._sem_desenho.clear()
        self._falhou.clear()
        falta = list(self.painel.erros)
        self.painel.erros.clear()
        for pid in falta:
            self.pedir(pid)
        self.painel._assinatura = None
        self.painel.redesenhar()

    def _chegou(self, pid, erro):
        if isinstance(pid, int) and pid < 0:
            self.painel.chegou_desenho(-pid)
        else:
            self.painel.chegou(pid, erro)

    def guardar_apelido(self, nome, pid):
        self.prefs["apelidos"][chave_apelido(nome)] = pid
        self.prefs.salvar()
        b = self.painel.batalha
        b.adversarios, b.meus = b._resolve(b.adversarios), b._resolve(b.meus)
        self.painel._assinatura = None
        self.painel.receber(False)

    def sair(self):
        self.vigia.parar()
        self.vigia.wait(3000)
        self.tray.hide()
        self.app.quit()


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    saidas = [RotatingFileHandler(CACHE / "log.txt", maxBytes=300_000, backupCount=1, encoding="utf8")]
    if sys.stderr:              # no Windows, o programa empacotado não tem terminal
        saidas.append(logging.StreamHandler())
        saidas[-1].setLevel(logging.WARNING)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=saidas)
    if sys.platform != "win32":
        os.environ["QT_QPA_PLATFORM"] = "xcb"       # no Wayland, só o XWayland deixa ficar por cima do jogo
    app = QApplication(sys.argv)
    app.setApplicationName("PokeMMO Helper")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(tema.icone_app())
    trava = QLockFile(str(CACHE / "app.lock"))
    trava.setStaleLockTime(0)
    if not trava.tryLock(100):
        QMessageBox.information(None, "PokeMMO Helper", "O PokeMMO Helper já está aberto.\n"
                                "O ícone dele aparece dentro da janela do PokeMMO.")
        return 0
    sys.excepthook = lambda *a: log.error("erro não tratado\n%s", "".join(traceback.format_exception(*a)))
    overlay = Overlay(app)
    app.aboutToQuit.connect(trava.unlock)
    codigo = app.exec()
    del overlay
    logging.shutdown()
    os._exit(codigo)        # não espera downloads pendentes
