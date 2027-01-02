"""Painel do overlay: topo com os Pokémon da batalha, abas e o conteúdo de cada uma."""
import re

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QBoxLayout, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from .. import texto
from ..batalha import Batalha
from ..guia import FILTROS, Guia
from ..pokedb import confrontos, effectiveness
from . import tema
from .competitivo import Competitivo, Vagas
from .pecas import (Barras, BotaoIcone, Elo, Fluxo, Foto, Golpes, Grade, Item, Lutador, Opcao, Selo, coluna, etiquetas, linha, rotulo)

TIME, TIERS = "Time", "Tiers"
GERAIS = (TIME, TIERS)          # as que não são de um Pokémon só
ABAS = ["Resumo", "Meta", "Golpes", "Evolução", "Locais", "Dados", TIME, TIERS]
SEMPRE = ("Resumo", *GERAIS)    # as que existem mesmo sem um Pokémon aberto
CORES = {"bom": tema.BOM, "certo": tema.CERTO, "medio": tema.MEDIO, "ruim": tema.RUIM}
JANELA = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint
MIN_W, MIN_H = 312, 270
LARGO = 760             # daqui para cima a ficha cabe em duas colunas
MAX_TEXTO = 1000        # linhas mais compridas que isso cansam de ler: o conteúdo fica no meio


def limpar(layout):
    while layout.count():
        i = layout.takeAt(0)
        if w := i.widget():
            w.hide()
            w.deleteLater()


class Canto(QWidget):
    """Alça de redimensionar. Própria porque a do sistema nem sempre avisa quando o mouse é solto."""

    def __init__(self, painel):
        super().__init__(painel)
        self.painel, self.ini = painel, None
        self.setFixedSize(20, 20)
        self.setCursor(Qt.SizeFDiagCursor)
        self.setToolTip("Arraste para mudar o tamanho")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.ini = (e.globalPosition().toPoint(), self.painel.size())

    def mouseMoveEvent(self, e):
        if self.ini:
            d = e.globalPosition().toPoint() - self.ini[0]
            self.painel.resize(max(MIN_W, self.ini[1].width() + d.x()), max(MIN_H, self.ini[1].height() + d.y()))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.ini:
            self.ini = None
            self.painel.movido.emit()


class Painel(Competitivo, QWidget):
    fechar = Signal()
    maximizar = Signal(bool)            # ocupar a janela do jogo inteira, ou voltar ao tamanho de antes
    pedir = Signal(object)              # precisa dos dados completos deste Pokémon (ou "local:...")
    pedir_sprite = Signal(int)
    tentar = Signal()                   # baixar de novo o que falhou
    apelido = Signal(str, int)          # apelido lido na tela -> espécie escolhida
    movido = Signal()
    devolver_foco = Signal()            # terminou de digitar: o teclado volta para o jogo

    def __init__(self, db, prefs):
        super().__init__(None, JANELA)
        self.db, self.prefs, self.guia = db, prefs, Guia(db)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("PokeMMO Helper")
        self.setMinimumSize(MIN_W, MIN_H)
        self.batalha = Batalha()
        self.regiao, self.local_atual, self.regiao_vista = "hoenn", "", None
        self.escolha = ("adv", 0)       # ("adv"|"meu", posição) ou ("busca", 0)
        self.consulta = None            # página aberta pela busca: número do Pokémon ou "golpe:flamethrower"
        self.pilha, self._volta = [], None      # páginas anteriores, para o "Voltar"
        self.filtro, self.tudo = "tudo", False
        self.aba, self.grupo = "Resumo", None
        self.tier, self._aba_antes = "todos", "Resumo"     # o tier à vista e a aba em que se estava antes da lista
        self.buscando, self.nomear = False, None
        self.erros, self._inimigos = {}, set()
        self.sem_rede = ""              # por que nada baixa, ou "" se está tudo bem
        self._assinatura = None
        self._arraste = None
        self.maximizado, self._corpo = False, None
        self._iniciar_competitivo()

        self.canto = Canto(self)
        self.raiz = QVBoxLayout(self)
        self.raiz.setContentsMargins(9, 8, 9, 6)
        self.raiz.setSpacing(4)
        self.topo = QWidget()
        h = QHBoxLayout(self.topo)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(5)
        self.area_lut = QWidget()
        self.lut = QHBoxLayout(self.area_lut)
        self.lut.setContentsMargins(0, 0, 0, 0)
        self.lut.setSpacing(5)
        h.addWidget(self.area_lut, 1)
        self.b_busca = BotaoIcone("lupa", "Buscar Pokémon, golpes, itens e mais")
        self.b_busca.setCheckable(True)
        self.b_busca.clicked.connect(lambda: self.abrir_busca(not self.buscando))
        self.b_fechar = BotaoIcone("fechar", "Recolher")
        self.b_fechar.clicked.connect(self.fechar)
        self.b_max = BotaoIcone("maximizar", "Maximizar")
        self.b_max.clicked.connect(lambda: self.maximizar.emit(not self.maximizado))
        botoes = QWidget()
        self.botoes = QGridLayout(botoes)
        self.botoes.setContentsMargins(0, 0, 0, 0)
        self.botoes.setSpacing(5)
        h.addWidget(botoes, 0, Qt.AlignTop)
        self.raiz.addWidget(self.topo)

        self.campo = QLineEdit()
        self.campo.setPlaceholderText("Pokémon, golpe, habilidade, item, local…")
        self.campo.setFont(tema.fonte(13))
        self.campo.textChanged.connect(lambda: self.montar_corpo())
        self.campo.returnPressed.connect(self._primeiro)
        self.campo.installEventFilter(self)
        self.raiz.addWidget(self.campo)

        self.linha_abas = QWidget()
        # As abas do Pokémon e as gerais ficam lado a lado, ou em duas linhas quando o painel é estreito.
        fora = QBoxLayout(QBoxLayout.LeftToRight, self.linha_abas)
        fora.setContentsMargins(0, 0, 0, 0)
        fora.setSpacing(4)
        partes = []
        for _ in range(2):
            w = QWidget()
            a = QHBoxLayout(w)
            a.setContentsMargins(0, 0, 0, 0)
            a.setSpacing(4)
            partes.append(a)
            fora.addWidget(w, 1)
        self.abas = {}
        for n in ABAS:
            b = Opcao(n)
            b.clicked.connect(lambda _=0, n=n: self.trocar_aba(n))
            self.abas[n] = b
            partes[n in GERAIS].addWidget(b, 1)
        self.raiz.addWidget(self.linha_abas)

        self.faixa = QWidget()
        f = QHBoxLayout(self.faixa)
        f.setContentsMargins(0, 2, 0, 2)
        f.setSpacing(8)
        self.faixa.hide()
        self.raiz.addWidget(self.faixa)

        self.rolagem = QScrollArea()
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rolagem.setFocusPolicy(Qt.NoFocus)
        self.rolagem.viewport().setAutoFillBackground(False)
        self.raiz.addWidget(self.rolagem, 1)
        for w in (self.topo, self.area_lut):
            w.installEventFilter(self)
        self.setFont(tema.fonte())
        self.setStyleSheet(tema.css())
        self.redesenhar()

    # ------------------------------------------------------------ janela
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(tema.CONTORNO, 1))
        p.setBrush(tema.FUNDO)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 10, 10)
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.3))
        w, h = self.width(), self.height()
        for d in (5, 9) if not self.maximizado else ():
            p.drawLine(w - 4 - d, h - 5, w - 5, h - 4 - d)

    def resizeEvent(self, _):
        self.canto.move(self.width() - 20, self.height() - 20)
        self.canto.raise_()
        self._arrumar_abas()
        if self._corpo:
            if self._corpo[1] != self.largo:
                self.montar_corpo()
            else:
                self._margens()

    @property
    def largo(self): return self.width() >= LARGO

    def _arrumar_abas(self):
        """Com um Pokémon aberto são oito abas: no painel estreito, as gerais descem para uma segunda linha."""
        tem = self.abas["Meta"].isVisibleTo(self.linha_abas)
        fora = self.linha_abas.layout()
        duas = tem and self.width() < 480
        fora.setDirection(QBoxLayout.TopToBottom if duas else QBoxLayout.LeftToRight)
        fora.setSpacing(0 if duas else 4)
        fora.setStretch(0, 6 if tem else 1)
        fora.setStretch(1, 2)

    def _margens(self):
        v, _, inteiro = self._corpo
        sobra = max(0, self.width() - 28 - MAX_TEXTO) // 2
        self.linha_abas.layout().setContentsMargins(sobra, 0, sobra, 0)
        sobra = 0 if inteiro else sobra
        v.setContentsMargins(3 + sobra, 4, 7 + sobra, 10)

    def marcar_maximizado(self, sim):
        self.maximizado = sim
        self.b_max.nome = "restaurar" if sim else "maximizar"
        dica = "Voltar ao tamanho de antes" if sim else "Maximizar"
        self.b_max.setToolTip(dica)
        self.b_max.setAccessibleName(dica)
        self.canto.setVisible(not sim)
        self._assinatura = None
        self.redesenhar()
        self.update()

    def _arrumar_botoes(self, em_linha):
        """Lado a lado quando sobra largura; senão em duas linhas, para não apertar os Pokémon do topo."""
        for b, lugar in ((self.b_busca, (0, 0)), (self.b_max, (0, 1) if em_linha else (1, 1)),
                         (self.b_fechar, (0, 2) if em_linha else (0, 1))):
            self.botoes.removeWidget(b)
            self.botoes.addWidget(b, *lugar)
        self.botoes.setHorizontalSpacing(5)

    def eventFilter(self, o, e):
        t = e.type()
        if o is self.campo:
            if t == QEvent.MouseButtonPress:
                self._foco(True)
            elif t == QEvent.KeyPress and e.key() == Qt.Key_Escape:
                self.abrir_busca(False)
                return True
            return False
        if t == QEvent.MouseButtonDblClick and e.button() == Qt.LeftButton and not isinstance(o, Lutador):
            self._arraste = None
            self.maximizar.emit(not self.maximizado)
            return True
        if self.maximizado:             # não há para onde arrastar
            return False
        # Arrastar por qualquer ponto do topo, inclusive em cima dos botões dos Pokémon.
        if t == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            self._arraste = (e.globalPosition().toPoint(), self.pos(), False)
        elif t == QEvent.MouseMove and self._arraste:
            ini, pos, movendo = self._arraste
            d = e.globalPosition().toPoint() - ini
            if movendo or d.manhattanLength() > 6:
                self._arraste = (ini, pos, True)
                self.move(pos + d)
                return True
        elif t == QEvent.MouseButtonRelease and self._arraste:
            moveu = self._arraste[2]
            self._arraste = None
            if moveu:
                self.movido.emit()
                if isinstance(o, Lutador):
                    o.setDown(False)
                    return True
        return False

    @property
    def arrastando(self):
        return bool(self._arraste and self._arraste[2]) or bool(self.canto.ini)

    def _foco(self, ligar):
        """O painel nunca tira o teclado do jogo, a não ser enquanto se digita na busca."""
        from ..system import accept_focus
        tinha = self.isActiveWindow()
        accept_focus(self, ligar)
        if ligar:
            self.activateWindow()
            self.campo.setFocus(Qt.OtherFocusReason)
        else:
            self.campo.clearFocus()
            if tinha:
                self.devolver_foco.emit()

    # ------------------------------------------------------------ estado
    def receber(self, nova):
        if nova:
            self.consulta, self.pilha = None, []
            self.escolha = ("adv", 0)
            self._sair_dos_tiers()
            if self.buscando and not self.campo.text():
                self.abrir_busca(False)
        inimigos = {g["id"] for g in self._grupos("adv")}
        if inimigos - self._inimigos and self.escolha[0] == "meu":
            self.escolha = ("adv", 0)       # entrou um inimigo diferente: é ele que interessa agora
        self._inimigos = inimigos
        for g in self._grupos("adv") + self._grupos("meu"):
            if g["id"]:
                self.pedir.emit(g["id"])
        self.redesenhar()

    def _sair_dos_tiers(self):
        if self.aba in GERAIS:
            self.aba = self._aba_antes

    def _grupos(self, lado):
        return Batalha.grupos(self.batalha.adversarios if lado == "adv" else self.batalha.meus)

    def _atual(self):
        """(lado, grupo) do Pokémon selecionado, ou (None, None)."""
        lado, i = self.escolha
        guia = isinstance(self.consulta, str)
        aberto = {"id": None if guia else self.consulta, "guia": self.consulta if guia else None, "raw": "",
                  "niveis": [], "sexo": "", "qtd": 1}
        if lado == "busca" and self.consulta:
            return "busca", aberto
        ordem = [lado] if lado in ("adv", "meu") else []
        for l in ordem + ["adv", "meu"]:
            gs = self._grupos(l)
            if gs:
                return l, gs[min(i, len(gs) - 1) if l == lado else 0]
        if self.consulta:
            return "busca", aberto
        return None, None

    def _outro(self, lado):
        """Pokémon do outro lado, usado nas comparações."""
        gs = self._grupos({"adv": "meu", "meu": "adv"}.get(lado, "meu"))
        return next((g for g in gs if g["id"]), None)

    def tipos(self, pid):
        d = self.db.cached(pid)
        return (d or self.db.by_id[pid])["types"]

    def stats(self, pid):
        d = self.db.cached(pid)
        return (d or self.db.by_id[pid])["stats"]

    def chegou(self, pid, erro=""):
        """Dados completos (ou um desenho) terminaram de baixar."""
        if erro:
            self.erros[pid] = erro
        else:
            self.erros.pop(pid, None)
        self._assinatura = None
        self.redesenhar()

    def avisar(self, motivo):
        """Mostra por que nada está baixando, em qualquer aba. Vazio tira o aviso."""
        if motivo == self.sem_rede:
            return
        self.sem_rede = motivo
        f = self.faixa.layout()
        limpar(f)
        self.faixa.setVisible(bool(motivo))
        if motivo:
            f.addWidget(rotulo(motivo, 12, tema.RUIM), 1)
            b = Opcao("Tentar de novo", True, forte=True)
            b.clicked.connect(self.tentar)
            f.addWidget(b, 0, Qt.AlignTop)
        self.montar_corpo()

    def chegou_desenho(self, pid):
        """Na lista de tiers e nos times chegam muitos desenhos seguidos: basta repintar, sem montar tudo de novo."""
        no_topo = {g["id"] for g in self._grupos("adv") + self._grupos("meu")} | {self.consulta}
        grades = [w for c in (Grade, Vagas) for w in self.rolagem.widget().findChildren(c)] if (
            self.aba in GERAIS and not self.buscando) else []
        for w in grades:
            w.chegou(pid)
        if not grades or pid in no_topo:
            self._assinatura = None
            self.redesenhar()

    def abrir_pagina(self, chave):
        """Abre um Pokémon (número) ou uma página do guia ("golpe:flamethrower")."""
        chave = int(chave) if str(chave).isdigit() else chave
        lado, _ = self._atual()
        if self.aba in GERAIS or lado and not (lado == "busca" and self.consulta == chave):
            rolado = 0 if self.buscando else self.rolagem.verticalScrollBar().value()
            self.pilha = self.pilha[-30:] + [(self.escolha, self.consulta, self.aba, self.grupo, self.tudo, rolado)]
        if self.aba in GERAIS:
            self.aba = "Resumo"
        self.consulta, self.escolha = chave, ("busca", 0)
        if isinstance(chave, int) or chave.startswith("local:"):
            self.pedir.emit(chave)
        self.grupo, self.tudo = None, False
        self.abrir_busca(False)

    def voltar(self):
        self.escolha, self.consulta, self.aba, self.grupo, self.tudo, self._volta = self.pilha.pop()
        self._assinatura = None
        self.redesenhar()

    def abrir_busca(self, sim, nomear=None):
        self.buscando, self.nomear, self.filtro = sim, nomear, "tudo"
        self.para_time = self.para_time and sim
        self.b_busca.setChecked(sim)
        self.campo.blockSignals(True)
        self.campo.clear()
        self.campo.blockSignals(False)
        self._assinatura = None
        self.redesenhar()
        self._foco(sim)

    def trocar_aba(self, n):
        if n in GERAIS and self.aba not in GERAIS:
            self._aba_antes = self.aba
        self.aba = n
        self.regiao_vista = None
        self._assinatura = None
        self.redesenhar()

    def _primeiro(self):
        r = self._resultados()
        if r and self.campo.text().strip():
            self._escolheu(next(b["v"] for b in r if b["t"] == "item"))

    def _escolheu(self, chave):
        if self.nomear:
            nome = self.nomear
            self.abrir_busca(False)
            self.apelido.emit(nome, int(chave))
        elif self.para_time:
            self.abrir_busca(False)
            self.por_no_time(int(chave))
        else:
            self.abrir_pagina(chave)

    def _resultados(self):
        if self.nomear or self.para_time:
            achou = self.guia.buscar(self.campo.text(), "pokemon", limite=30) if self.campo.text().strip() else []
            return [b for b in achou if not self.para_time or b["v"] in self.motor.quem and b["v"] not in self.time]
        return self.guia.buscar_ou_tudo(self.campo.text(), self.filtro, self.regiao)

    # ------------------------------------------------------------ montagem
    def redesenhar(self):
        lado, g = self._atual()
        chave = lambda l: [(x["id"], x["raw"], tuple(x["niveis"]), x["sexo"], x["qtd"]) for x in self._grupos(l)]
        outro = self._outro(lado) if g else None
        sinal = (self.tier, self.para_time, chave("adv"), chave("meu"), self.escolha, self.consulta, self.aba, self.grupo, self.buscando,
                 self.nomear, self.filtro, self.tudo, len(self.pilha), self.regiao, self.local_atual, self.regiao_vista, self.batalha.ativa,
                 bool(g and g["id"] and self.db.cached(g["id"])), outro and outro["id"])
        if sinal == self._assinatura:
            return
        self._assinatura = sinal
        self._montar_topo(*(None, None) if self.aba in GERAIS and not self.buscando else (lado, g))
        self.campo.setVisible(self.buscando)
        tem = bool(g and g["id"])
        self.linha_abas.setVisible(not self.buscando)
        for n, b in self.abas.items():
            b.setVisible(tem or n in SEMPRE)
            b.setChecked(n == (self.aba if tem or self.aba in GERAIS else "Resumo"))
            b.update()
        self._arrumar_abas()
        self.montar_corpo()

    def _montar_topo(self, lado, g):
        limpar(self.lut)
        n = 0
        pos = {"adv": 0, "meu": 0}
        for l, titulo, cor in (("adv", "Inimigo", tema.RUIM), ("meu", "Seu", tema.BOM)):
            for i, x in enumerate(self._grupos(l)):
                niv = x["niveis"]
                det = "" if not niv else f"Nv. {niv[0]}" if len(set(niv)) == 1 else f"Nv. {min(niv)}–{max(niv)}"
                if x["qtd"] > 1:
                    det = f"×{x['qtd']} {det}".strip()
                nome = self.db.by_id[x["id"]]["name"] if x["id"] else x["raw"] or "?"
                self._lutador(titulo, nome, det, x["id"], cor, lado == l and g is not None and
                              (x["id"], x["raw"]) == (g["id"], g["raw"]), (l, i))
                n += 1
        if self.consulta:
            self._lutador(self.guia.rotulo(self.consulta), self.guia.nome(self.consulta), "",
                          self.consulta if isinstance(self.consulta, int) else None, tema.FRACO, lado == "busca",
                          ("busca", 0))
            n += 1
        if not n:
            t = rotulo("PokeMMO Helper", 14, None, True, False, 4)
            t.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.lut.addWidget(t)
        if not n or self.maximizado:
            self.lut.addStretch(0 if n else 1)
        self._arrumar_botoes(not n or self.maximizado)

    def _lutador(self, titulo, nome, det, pid, cor, marcado, escolha):
        sprite = self.db.sprite_path(pid) if pid else None
        if sprite and not sprite.exists():
            self.pedir_sprite.emit(pid)
        b = Lutador(titulo, nome, det, sprite, cor)
        b.setChecked(marcado)
        b.installEventFilter(self)

        def clicou():
            if escolha[0] != "busca":
                self.pilha = []
            self.escolha = escolha
            self._sair_dos_tiers()
            self._assinatura = None
            if self.buscando:
                self.abrir_busca(False)
            else:
                self.redesenhar()
        b.clicked.connect(clicou)
        if self.maximizado:
            b.setMaximumWidth(260)
        self.lut.addWidget(b, 1)

    def montar_corpo(self):
        lado, g = self._atual()
        geral = self.aba in GERAIS and not self.buscando
        tiers = geral and self.aba == TIERS
        if geral:
            lado = g = None
        marca = (self.buscando, self.aba, self.tier if tiers else self.grupo, g and (g["id"] or g.get("guia")), lado,
                 (self.campo.text(), self.filtro) if self.buscando else None)
        manter = self.rolagem.verticalScrollBar().value() if marca == getattr(self, "_marca", None) else 0
        if self._volta is not None:
            manter, self._volta = self._volta, None
        self._marca = marca
        w, v = coluna(5)
        self._corpo = (v, self.largo, tiers)
        self._margens()
        if lado == "busca" and self.pilha and not self.buscando:
            b = Opcao("‹ Voltar", True)
            b.setCheckable(False)
            b.clicked.connect(self.voltar)
            v.addWidget(b, 0, Qt.AlignLeft)
        if self.buscando:
            self._busca(v)
        elif tiers:
            self._blocos(v, self.guia.tier_list(self.tier))
        elif geral:
            self._time(v)
        elif not g:
            self._vazio(v)
        elif g.get("guia"):
            alvo = next((x for x in self._grupos("adv") if x["id"]), None)
            self._blocos(v, self.guia.pagina(
                g["guia"], alvo and (self.db.by_id[alvo["id"]]["name"], self.tipos(alvo["id"])), self.grupo,
                self.tudo, self.regiao, g["guia"] in self.erros))
        elif not g["id"]:
            self._desconhecido(v, g)
        else:
            d = self.db.cached(g["id"])
            {"Resumo": self._resumo, "Meta": self._meta, "Golpes": self._golpes, "Evolução": self._evolucao, "Locais": self._locais,
             "Dados": self._dados}[self.aba](v, lado, g, d)
        v.addStretch(1)
        self.rolagem.setWidget(w)
        QTimer.singleShot(0, lambda: self.rolagem.verticalScrollBar().setValue(manter))

    def _titulo(self, v, t):
        v.addWidget(rotulo(t, 13, None, True, topo=5 if v.count() else 0))

    def _acao(self, nome, valor):
        if nome == "abrir":
            return self._escolheu(valor)
        if nome == "grupo":
            self.grupo, self.tudo = valor, False
        elif nome == "tudo":
            self.tudo = True
        elif nome == "filtro":
            self.filtro = valor
        elif nome == "tier":
            self.tier = valor
        self._assinatura = None
        self.redesenhar()

    def _blocos(self, v, blocos):
        """Desenha as páginas do guia (ver guia.py)."""
        for b in blocos:
            t = b["t"]
            if t == "h":
                self._titulo(v, b["x"])
            elif t == "p":
                c = b.get("c", "")
                v.addWidget(rotulo(b["x"], 11 if c == "nota" else 12, {"bom": tema.BOM, "ruim": tema.RUIM,
                                   "fraco": tema.FRACO, "nota": tema.FRACO}.get(c), c in ("bom", "ruim", "forte")))
            elif t == "tipos":
                w = etiquetas(b["v"])
                if b.get("fim"):
                    h = QHBoxLayout()
                    h.addWidget(w, 1)
                    h.addWidget(rotulo(b["fim"], 12, tema.FRACO, quebra=False))
                    v.addLayout(h)
                else:
                    v.addWidget(w)
            elif t == "linha":
                cor = {"bom": tema.BOM, "ruim": tema.RUIM}.get(b.get("c"))
                v.addWidget(linha(b["n"], etiquetas(b["tipos"]) if "tipos" in b else rotulo(b["x"], 12, cor)))
            elif t == "botao":
                w = Opcao(b["x"], True, forte=True)
                w.clicked.connect(lambda _=0, b=b: self._acao(b["a"], b["v"]))
                v.addWidget(w, 0, Qt.AlignLeft)
            elif t == "opcoes":
                w = QWidget()
                fl = Fluxo(4)
                w.setLayout(fl)
                for k, nome, on, _ in b["v"]:
                    o = Opcao(nome, True)
                    o.setChecked(on)
                    o.clicked.connect(lambda _=0, a=b["a"], k=k: self._acao(a, k))
                    fl.addWidget(o)
                v.addWidget(w)
            elif t == "item":
                w = Item(b["x"], b.get("tipos", ()), None, b.get("det", ""))
                w.clicked.connect(lambda _=0, b=b: self._acao(b["a"], b["v"]))
                v.addWidget(w)
            elif t == "golpes":
                v.addWidget(self._tabela(b["v"]))
            elif t == "selo":
                if v.count() > 1:
                    v.addSpacing(10)
                v.addWidget(Selo(b["tier"], b["x"], CORES[b["c"]]))
            elif t == "grade":
                w = Grade([(int(p), n, tipos) for p, n, tipos in b["v"]], self.db.sprite_path)
                w.clicado.connect(lambda pid, a=b["a"]: self._acao(a, pid))
                w.falta.connect(self.pedir_sprite)
                v.addWidget(w)
            elif t == "espera":
                self._esperando(v, {"id": b["v"]})

    def _tabela(self, linhas, contra=None, proprios=()):
        w = Golpes(linhas, contra, proprios)
        w.clicado.connect(lambda n: (c := self.guia.golpe_por_nome(re.sub(r"^Hidden Power .*", "Hidden Power", n))) and self.abrir_pagina(c))
        return w

    def _esperando(self, v, g):
        pid = g["id"]
        if pid in self.erros:
            if self.sem_rede:           # o motivo e o botão já estão no aviso de cima
                v.addWidget(rotulo("Esta parte ainda não foi baixada.", 12, tema.FRACO))
                return
            v.addWidget(rotulo(self.erros[pid], 12, tema.RUIM))
            b = Opcao("Tentar de novo", True, forte=True)

            def de_novo():
                self.erros.pop(pid, None)
                self.pedir.emit(pid)
                self.montar_corpo()
            b.clicked.connect(de_novo)
            v.addWidget(b, 0, Qt.AlignLeft)
        else:
            v.addWidget(rotulo("Buscando no Pokémon DB…", 12, tema.FRACO))

    # ------------------------------------------------------------ telas
    def _vazio(self, v):
        self._titulo(v, "Nenhuma batalha na tela")
        v.addWidget(rotulo("Quando uma batalha começar, o adversário e o seu Pokémon aparecem aqui sozinhos.", 12,
                           tema.FRACO))
        nome, jogos = texto.REGIOES[self.regiao]
        v.addWidget(linha("Jogo", f"{nome} ({' e '.join(jogos)})", 50))
        if self.local_atual:
            v.addWidget(linha("Local", self.local_atual, 50))
        b = Opcao("Buscar Pokémon, golpes, itens…", True, forte=True)
        b.clicked.connect(lambda: self.abrir_busca(True))
        v.addWidget(b, 0, Qt.AlignLeft)

    def _desconhecido(self, v, g):
        self._titulo(v, f"“{g['raw']}” é qual Pokémon?")
        v.addWidget(rotulo("Parece um apelido. Escolha a espécie uma vez e eu lembro nas próximas batalhas.", 12,
                           tema.FRACO))
        b = Opcao("Escolher espécie", True, forte=True)
        b.clicked.connect(lambda: self.abrir_busca(True, g["raw"]))
        v.addWidget(b, 0, Qt.AlignLeft)

    def _busca(self, v):
        if self.nomear:
            v.addWidget(rotulo(f"Qual é a espécie de “{self.nomear}”?", 12, tema.FRACO))
        elif self.para_time:
            v.addWidget(rotulo("Qual Pokémon entra no time? Digite o nome.", 12, tema.FRACO))
        else:
            self._blocos(v, [{"t": "opcoes", "a": "filtro", "v": [[k, n, k == self.filtro, False] for k, n in FILTROS]}])
        res = self._resultados()
        if self.campo.text().strip() and not res:
            v.addWidget(rotulo("Nada com esse nome até a 5ª geração.", 12, tema.FRACO))
        if not (self.nomear or self.para_time) and not self.campo.text().strip() and self.filtro == "tudo":
            v.addWidget(rotulo("Digite o nome em inglês, como aparece no jogo, ou escolha um filtro para ver a lista.", 12, tema.FRACO))
        self._blocos(v, res)

    def _colunas(self, v):
        """Com espaço, a ficha se divide em duas colunas; sem ele, segue tudo em uma só."""
        if not self.largo:
            return v, v
        h = QHBoxLayout()
        h.setSpacing(32)
        v.addLayout(h)
        lados = []
        for _ in range(2):
            w, c = coluna(5)
            h.addWidget(w, 1)
            lados.append(c)
        return lados

    def _resumo(self, v, lado, g, d):
        esquerda, direita = self._colunas(v)
        self._resumo_de_cima(esquerda, g, d)
        self._resumo_de_baixo(direita, lado, g, d)
        if esquerda is not direita:
            esquerda.addStretch(1)
            direita.addStretch(1)

    def _resumo_de_cima(self, v, g, d):
        pid, tipos = g["id"], self.tipos(g["id"])
        topo = QWidget()
        h = QHBoxLayout(topo)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        h.addWidget(Foto(self.db.sprite_path(pid)), 0, Qt.AlignTop)
        lado_foto, c = coluna(5)
        sexo = {"f": "♀ ", "m": "♂ "}.get(g["sexo"], "") if not (d and d["gender"] == "Genderless") else ""
        c.addWidget(rotulo(f"{sexo}Nº {pid}", 12, tema.FRACO, quebra=False))
        c.addWidget(etiquetas([(t, "") for t in tipos]))
        tier = self.guia.tiers.de(pid)
        cor = CORES.get(tier["cor"], tema.FRACO)
        c.addWidget(rotulo("Tier no PvP", 12, tema.FRACO))
        c.addWidget(Selo(tier["tier"], tier["veredito"], cor))
        c.addWidget(rotulo(tier["det"], 12, tema.FRACO))
        c.addStretch(1)
        h.addWidget(lado_foto, 1)
        v.addWidget(topo)
        for t in tier["mais"]:
            v.addWidget(rotulo(t))

        for titulo, lista in confrontos(tipos):
            self._titulo(v, titulo)
            v.addWidget(etiquetas([(t, texto.vezes(m)) for t, m in lista]) if lista else
                        rotulo("Nenhum tipo", 12, tema.FRACO))

    def _resumo_de_baixo(self, v, lado, g, d):
        pid, tipos = g["id"], self.tipos(g["id"])
        outro = self._outro(lado)
        if outro and lado != "busca":
            nome = self.db.by_id[outro["id"]]["name"]
            self._titulo(v, f"Contra {'o seu ' if lado == 'adv' else ''}{nome}")
            ot = self.tipos(outro["id"])
            v.addWidget(linha("Ele ataca" if lado == "adv" else "Você ataca",
                              etiquetas([(t, texto.vezes(effectiveness(t, ot))) for t in tipos])))
            v.addWidget(linha("Você ataca" if lado == "adv" else "Ele ataca",
                              etiquetas([(t, texto.vezes(effectiveness(t, tipos))) for t in ot])))
            a, b = self.stats(pid)[5], self.stats(outro["id"])[5]
            seu, dele = (b, a) if lado == "adv" else (a, b)
            frase, cor = (("Você é mais rápido", tema.BOM) if seu > dele else ("Ele é mais rápido", tema.RUIM)
                          if dele > seu else ("Empate", tema.TEXTO))
            v.addWidget(linha("Velocidade", rotulo(f"{frase} ({seu} × {dele})", 12, cor)))

        self._titulo(v, "Habilidades")
        if d:
            for a in d["abilities"]:
                nome, chave = a["name"] + (" (oculta)" if a["hidden"] else ""), self.guia.habilidade_por_nome(a["name"])
                w = Elo(nome) if chave else rotulo(nome, 12, None, True)
                if chave:
                    w.clicado.connect(lambda c=chave: self.abrir_pagina(c))
                v.addWidget(w)
                if a["desc"]:
                    v.addWidget(rotulo(a["desc"], 12, tema.FRACO))
        else:
            self._esperando(v, g)
        self._titulo(v, "Status base")
        if outro and lado != "busca":
            v.addWidget(rotulo(f"Traço branco: {self.db.by_id[outro['id']]['name']}", 11, tema.FRACO))
        v.addWidget(Barras(self.stats(pid), self.stats(outro["id"]) if outro and lado != "busca" else None))
        v.addWidget(rotulo(self.guia.tiers.de(pid)["fonte"], 11, tema.FRACO))

    def _golpes(self, v, lado, g, d):
        if not d or d["moves"] is None:
            return self._esperando(v, g)
        grupos = [k for k in texto.GRUPO if k in d["moves"]] + [k for k in d["moves"] if k not in texto.GRUPO]
        if not grupos:
            v.addWidget(rotulo("O Pokémon DB não lista golpes da Gen 5 para ele.", 12, tema.FRACO))
            return
        outro = self._outro(lado) if lado != "busca" else None
        contra, tipos = self.tipos(outro["id"]) if outro else None, self.tipos(g["id"])
        nivel = max(g["niveis"]) if g["niveis"] else None
        atual = self.grupo if self.grupo in grupos else grupos[0]
        w = QWidget()
        fl = Fluxo(4)
        w.setLayout(fl)
        for k in grupos:
            b = Opcao(texto.GRUPO.get(k, k), True)
            b.setChecked(k == atual)

            def clicou(_=0, k=k):
                self.grupo = k
                self._assinatura = None
                self.redesenhar()
            b.clicked.connect(clicou)
            fl.addWidget(b)
        v.addWidget(w)
        linhas = d["moves"][atual]
        if atual == "Moves learnt by level up" and nivel:
            sabe = []
            for r in linhas:
                if r[0].isdigit() and int(r[0]) <= nivel:
                    sabe = [x for x in sabe if x[1] != r[1]] + [r]
            if sabe:
                self._titulo(v, f"Prováveis no nível {nivel}")
                v.addWidget(self._tabela(sabe[-4:][::-1], contra, tipos))
                self._titulo(v, "Todos por nível")
        v.addWidget(self._tabela(linhas, contra, tipos))
        v.addWidget(rotulo("Lista de Black 2 e White 2. Alguns golpes podem ser diferentes no PokeMMO.", 11, tema.FRACO))

    def _evolucao(self, v, lado, g, d):
        if not d:
            return self._esperando(v, g)
        if not d["evolution"]:
            v.addWidget(rotulo("Não evolui e não vem de nenhum outro.", 12, tema.FRACO))
            return
        v.addWidget(rotulo("Toque em um Pokémon para abrir a ficha dele.", 11, tema.FRACO))
        vistos = set()
        for de, cond, para in d["evolution"]:
            for (slug, nome, pid), det in ((de, "Forma inicial da linha"), (para, texto.evolucao(cond) +
                                           (f", vindo de {de[1]}" if len(d["evolution"]) > 1 else ""))):
                if det.startswith("Forma") and pid in vistos:
                    continue
                vistos.add(pid)
                f = self.db.sprite_path(pid)
                if not f.exists():
                    self.pedir_sprite.emit(pid)
                b = Item(nome, (), f, det)
                b.setToolTip(det)
                b.clicked.connect(lambda _=0, i=pid: self.abrir_pagina(i))
                v.addWidget(b)

    def _locais(self, v, lado, g, d):
        if not d:
            return self._esperando(v, g)
        vista = self.regiao_vista or self.regiao
        w = QWidget()
        fl = Fluxo(4)
        w.setLayout(fl)
        for r, (nome, _) in texto.REGIOES.items():
            b = Opcao(nome, True, r == self.regiao)
            b.setChecked(r == vista)
            if r == self.regiao:
                b.setToolTip("Onde você está jogando agora")

            def clicou(_=0, r=r):
                self.regiao_vista = r
                self._assinatura = None
                self.redesenhar()
            b.clicked.connect(clicou)
            fl.addWidget(b)
        v.addWidget(w)
        self._titulo(v, "No PokeMMO")
        c = self.motor.captura(g["id"], [vista])
        v.addWidget(rotulo(self._onde(c) if c else f"Não aparece na natureza em {texto.REGIOES[vista][0]}.", 12))
        achou = False
        for jogos, onde in d["locations"]:
            meus = [j for j in jogos if j in texto.REGIOES[vista][1]]
            if not meus:
                continue
            achou = True
            self._titulo(v, " e ".join(meus))
            if vista == self.regiao and self.local_atual and self._aqui(onde):
                v.addWidget(rotulo(f"Aparece onde você está: {self.local_atual}", 12, tema.BOM, True))
            v.addWidget(rotulo(texto.local(onde)))
        if not achou:
            v.addWidget(rotulo("O Pokémon DB não tem locais dele neste jogo.", 12, tema.FRACO))
        v.addWidget(rotulo("Os outros locais são os do jogo original, e o PokeMMO muda alguns.", 11, tema.FRACO))

    def _aqui(self, onde):
        nomes, rota = [], False
        for t in onde.split(", "):       # o site abrevia: "Route 4, 6, 10, Berry Forest"
            if t.startswith("Route "):
                rota = True
            elif not t.isdigit():
                rota = False
            nomes.append(f"Route {t}" if rota and t.isdigit() else t)
        return self.local_atual.lower() in [n.lower() for n in nomes]

    def _dados(self, v, lado, g, d):
        if not d:
            return self._esperando(v, g)
        for k, nome in (("ev", "Dá de EV"), ("catch", "Captura"), ("exp", "Exp. base"), ("growth", "Crescimento"),
                        ("friendship", "Amizade"), ("gender", "Gênero"), ("eggs", "Grupo de ovo"),
                        ("cycles", "Ciclos de ovo"), ("height", "Altura"), ("weight", "Peso")):
            v.addWidget(linha(nome, texto.valor(k, d[k])))
        v.addWidget(linha("Espécie", d["species"] or "–"))
        jogos = texto.REGIOES[self.regiao][1]
        for quais, t in d["dex"]:
            if set(quais) & set(jogos):
                self._titulo(v, f"Pokédex de {' e '.join(j for j in quais if j in jogos)}")
                v.addWidget(rotulo(t))
                break
