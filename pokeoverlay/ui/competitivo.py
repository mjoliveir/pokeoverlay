"""As abas Meta (movesets do Pokémon aberto, com nota) e Time (o time do jogador e as melhores combinações com ele)."""
import logging
import re
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import texto
from ..explica import Explicador
from ..pokedb import TYPES
from ..times import COR, TAMANHO, Motor, letra
from ..tier import ORDEM
from . import tema
from .pecas import Fluxo, Item, Opcao, Selo, _miniatura, coluna, etiquetas, linha, rotulo

log = logging.getLogger("pokeoverlay")
CORES = {"bom": tema.BOM, "certo": tema.CERTO, "medio": tema.MEDIO, "ruim": tema.RUIM}
ATRIBUTO = {"HP": 0, "Atk": 1, "Def": 2, "SpA": 3, "SpD": 4, "Spe": 5}
FRASE = {"S": "Excelente", "A": "Muito bom", "B": "Bom", "C": "Razoável", "D": "Fraco", "E": "Muito fraco", "F": "Não serve"}
DO_TIME = {"S": "Pronto para competir", "A": "Muito forte", "B": "Bom, dá para melhorar", "C": "Razoável", "D": "Fraco",
           "E": "Muito fraco", "F": "Não aguenta o PvP"}


def cor_da_nota(nota):
    return CORES[COR[letra(nota)]]


class Vagas(QWidget):
    """Um time em quadros: desenho, nome e a nota de cada um. No time do jogador dá para tirar e colocar."""
    abrir = Signal(int)
    tirar = Signal(int)         # posição
    colocar = Signal()
    falta = Signal(int)         # desenho que ainda não foi baixado

    def __init__(self, quem, caminho, editar=False):
        super().__init__()
        self.quem = quem        # [(número, nome, linha de baixo, nota, destacado)]
        self.caminho, self.editar, self.sobre = caminho, editar, None
        self.n = TAMANHO if editar else len(quem)
        self.setMouseTracking(True)
        pol = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        pol.setHeightForWidth(True)
        self.setSizePolicy(pol)

    def _medidas(self, w):
        cols = 6 if w >= 470 else 3
        return cols, w / cols, 94

    def hasHeightForWidth(self): return True
    def heightForWidth(self, w): return -(-self.n // self._medidas(w)[0]) * 94
    def sizeHint(self): return QSize(300, self.heightForWidth(300))
    def minimumSizeHint(self): return QSize(150, 94)

    def quadro(self, i):
        cols, w, alto = self._medidas(self.width())
        return QRectF(i % cols * w, i // cols * alto, w, alto).adjusted(2, 2, -2, -2)

    def xis(self, i):
        q = self.quadro(i)
        return QRectF(q.right() - 23, q.y() + 2, 21, 21)

    def _em(self, p):
        """(posição, está em cima do X?) ou None."""
        for i in range(self.n):
            if self.quadro(i).contains(p) and (i < len(self.quem) or self.editar):
                return i, self.editar and i < len(self.quem) and self.xis(i).contains(p)
        return None

    def mouseMoveEvent(self, e):
        novo = self._em(e.position())
        if novo != self.sobre:
            self.sobre = novo
            self.setCursor(Qt.PointingHandCursor if novo else Qt.ArrowCursor)
            self.setToolTip("" if not novo else "Colocar um Pokémon" if novo[0] >= len(self.quem) else
                            f"Tirar {self.quem[novo[0]][1]} do time" if novo[1] else f"Abrir {self.quem[novo[0]][1]}")
            self.update()

    def leaveEvent(self, _):
        self.sobre = None
        self.update()

    def mouseReleaseEvent(self, e):
        onde = self._em(e.position())
        if e.button() != Qt.LeftButton or not onde:
            return
        if onde[0] >= len(self.quem):
            self.colocar.emit()
        elif onde[1]:
            self.tirar.emit(onde[0])
        else:
            self.abrir.emit(self.quem[onde[0]][0])

    def chegou(self, _pid):
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        k = self.devicePixelRatioF()
        for i in range(self.n):
            q = self.quadro(i)
            aceso = bool(self.sobre) and self.sobre[0] == i
            if i >= len(self.quem):
                if not self.editar:
                    continue
                p.setPen(QPen(tema.DESTAQUE if aceso else tema.CONTORNO, 1.3, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(q.adjusted(1, 1, -1, -1), 7, 7)
                c, cor = q.center(), tema.DESTAQUE if aceso else tema.FRACO
                p.setPen(QPen(cor, 2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(c.x() - 7, c.y() - 8, c.x() + 7, c.y() - 8)
                p.drawLine(c.x(), c.y() - 15, c.x(), c.y() - 1)
                p.setFont(tema.fonte(11))
                p.drawText(QRectF(q.x(), c.y() + 8, q.width(), 16), Qt.AlignCenter, "Colocar")
                continue
            pid, nome, baixo, nota, novo = self.quem[i]
            p.setPen(QPen(tema.DESTAQUE, 1.2) if novo else Qt.NoPen)
            p.setBrush(tema.REALCE if aceso else tema.FAIXA)
            p.drawRoundedRect(q.adjusted(.5, .5, -.5, -.5), 7, 7)
            arq = self.caminho(pid)
            if arq.exists():
                px = _miniatura(str(arq), arq.stat().st_mtime, round(52 * k))
                e = min(1, 52 / max(1, px.width(), px.height()))
                w, h = px.width() * e, px.height() * e
                p.drawPixmap(QRectF(q.center().x() - w / 2, q.y() + 3 + (52 - h) / 2, w, h), px, QRectF(px.rect()))
            else:
                self.falta.emit(pid)
            for t, y, f, cor in ((nome, 56, 11, tema.TEXTO), (baixo, 71, 10, tema.FRACO)):
                f = next((x for x in (tema.fonte(n, f == 11) for n in (f, f - 1)) if QFontMetrics(x).horizontalAdvance(t) <= q.width() - 6),
                         tema.fonte(9, f == 11))
                p.setFont(f)
                p.setPen(cor)
                p.drawText(QRectF(q.x() + 2, q.y() + y, q.width() - 4, 15), Qt.AlignCenter,
                           QFontMetrics(f).elidedText(t, Qt.ElideRight, int(q.width()) - 4))
            cor, r = cor_da_nota(nota), QRectF(q.x() + 4, q.y() + 4, 19, 19)
            p.setPen(Qt.NoPen)
            p.setBrush(cor)
            p.drawRoundedRect(r, 5, 5)
            p.setPen(tema.contraste(cor))
            p.setFont(tema.fonte(12, True))
            p.drawText(r, Qt.AlignCenter, letra(nota))
            if self.editar:
                r = self.xis(i)
                if aceso and self.sobre[1]:
                    p.setPen(Qt.NoPen)
                    p.setBrush(tema.RUIM)
                    p.drawRoundedRect(r, 5, 5)
                tema.simbolo(p, r.adjusted(1.5, 1.5, -1.5, -1.5), "fechar", tema.TINTA if aceso and self.sobre[1] else tema.FRACO)


PRIMEIRO = "primeiro"   # sem escolha: com espaço, os detalhes do primeiro time recomendado ficam ao lado dele


class Pronto(QObject):
    times = Signal(object, object)


class Competitivo:
    """Parte do painel que cuida das abas Meta e Time."""

    def _iniciar_competitivo(self):
        self._motor, self.equipe_jogo, self.sem_nome = None, [], 0
        self.meu_time = self._pref("time", None)            # None: segue o time do jogo
        self.tier_time = self._pref("time_tier", "OU")
        self.para_time, self.aberto_time = False, PRIMEIRO  # escolhendo na busca; time com os detalhes à mostra
        self._regioes = self._pref("regioes", None)         # de onde completar o time; None: só a atual; []: o jogo inteiro
        self._contas, self._contando = {}, None
        self._fila = ThreadPoolExecutor(1)
        self._pronto = Pronto()
        self._pronto.times.connect(self._times_prontos)

    def _pref(self, k, padrao):
        try:
            v = self.prefs[k]
        except KeyError:
            return padrao
        return padrao if v is None else v

    @property
    def motor(self):
        if not self._motor:
            self._motor = Motor()
        return self._motor

    # ------------------------------------------------------------ o time
    @property
    def time(self):
        """Chaves dos Pokémon do time que têm nota (todos, menos Unown e Smeargle)."""
        return [k for k in (self.equipe_jogo if self.meu_time is None else self.meu_time) if k in self.motor.quem]

    def receber_equipe(self, pids):
        """`pids`: 0 é alguém que não deu para reconhecer, None é vaga vazia."""
        self.equipe_jogo = [str(p) for p in pids if p]
        self.sem_nome = sum(p == 0 for p in pids)
        if self.meu_time is None and self.aba == "Time":
            self._refazer()

    # ------------------------------------------------------------ regiões
    @property
    def regioes(self):
        """Regiões de onde completar o time, a atual primeiro. Vazia: o jogo inteiro."""
        r = [self.regiao] if self._regioes is None else self._regioes
        return sorted((x for x in texto.REGIOES if x in r), key=lambda x: x != self.regiao)

    def mudar_regiao(self, nova):
        """O jogador chegou a outra região: ela entra na lista das que ele já abriu."""
        if nova != self.regiao and self._regioes != [] and nova not in self.regioes:
            self._guardar_regioes(self.regioes + [nova])
        self.regiao = nova

    def _guardar_regioes(self, r):
        self._regioes = self.prefs["regioes"] = [x for x in texto.REGIOES if x in r]
        self.aberto_time = PRIMEIRO

    def _marcar_regiao(self, r):
        atuais = self.regioes
        self._guardar_regioes([] if not r else [x for x in atuais if x != r] if r in atuais else atuais + [r])
        self._refazer()

    def _nomes_regioes(self, r):
        nomes = [texto.REGIOES[x][0] for x in r]
        return " ou ".join([", ".join(nomes[:-1]), nomes[-1]] if len(nomes) > 1 else nomes)

    def _onde(self, c):
        """Uma linha com o lugar de captura; `c` vem de Motor.captura."""
        if not c:
            return "não aparece na natureza. Vem de evento, fóssil, presente ou troca."
        pid, r, (lugar, jeito, de, ate, chance) = c
        return (f"{self.db.by_id[pid]['name']} em {lugar}, {texto.REGIOES[r][0]}, {jeito}, nível {de if de == ate else f'{de} a {ate}'}" +
                (f", chance de {chance}." if chance else "."))

    def _captura(self, i):
        """O melhor lugar para pegar o Pokémon do moveset `i`, de preferência onde o jogador está."""
        pid = self.motor.quem[self.motor.sets[i]["k"]][0]
        return self.motor.captura(pid, [self.regiao]) or self.motor.captura(pid, self.regioes) or self.motor.captura(pid)

    def _chave(self):
        return tuple(self.time), self.tier_time, tuple(self.regioes)

    def _refazer(self):
        self._assinatura = None
        self.redesenhar()

    def _mudar_time(self, novo):
        self.meu_time = novo
        self.aberto_time = PRIMEIRO
        self.prefs["time"] = novo
        self._refazer()

    def tirar_do_time(self, i):
        t = self.time
        del t[i]
        self._mudar_time(t)

    def por_no_time(self, pid):
        t = self.time
        if str(pid) not in t and len(t) < TAMANHO:
            self._mudar_time(t + [str(pid)])

    def _escolher_para_o_time(self):
        self.para_time = True
        self.abrir_busca(True)

    def _mostrado(self, i, de=None, novo=False):
        """Um quadro de Vagas para o moveset `i`; `de` é o Pokémon que o jogador tem hoje, se ainda vai evoluir."""
        m, k = self.motor, self.motor.sets[i]["k"]
        pid, nome = m.quem[k][0], m.nome(k)
        if de and de != k and m.quem.get(de):
            antes = m.quem[de]
            return antes[0], antes[1], f"vira {nome}" if antes[0] != pid else nome, int(m.nota[i]), novo
        return pid, nome, m.quem[k][3] if m.quem[k][3] in ORDEM[:3] else "sem tier", int(m.nota[i]), novo

    # ------------------------------------------------------------ contas em segundo plano
    def _contas_do_time(self):
        """O resultado para o time de agora, ou None enquanto calcula."""
        chave = self._chave()
        if chave in self._contas:
            return self._contas[chave]
        if self._contando != chave:
            self._contando = chave
            motor = self.motor

            def conta():
                try:
                    r = calcular(motor, list(chave[0]), chave[1], chave[2])
                except Exception:
                    log.exception("conta do time %s", chave)
                    r = {"erro": True}
                self._pronto.times.emit(chave, r)
            self._fila.submit(conta)
        return None

    def _times_prontos(self, chave, r):
        if len(self._contas) > 60:
            self._contas.clear()
        self._contas[chave] = r
        if self._contando == chave:
            self._contando = None
        if self.aba == "Time" and not self.buscando and chave == self._chave():
            self.montar_corpo()

    # ------------------------------------------------------------ aba Time
    def _pilulas(self, v, opcoes, atual, ao_clicar):
        w, fl = QWidget(), Fluxo(4)
        w.setLayout(fl)
        for k, nome in opcoes:
            b = Opcao(nome, True)
            b.setChecked(k in atual if isinstance(atual, list) else k == atual)
            b.clicked.connect(lambda _=0, k=k: ao_clicar(k))
            fl.addWidget(b)
        v.addWidget(w)

    def _botoes(self, v, pares):
        w, fl = QWidget(), Fluxo(6)
        w.setLayout(fl)
        for nome, acao, forte in pares:
            b = Opcao(nome, True, forte=forte)
            if not forte:
                b.setCheckable(False)
                b.setFixedHeight(28)
            b.clicked.connect(lambda _=0, a=acao: a())
            fl.addWidget(b)
        v.addWidget(w)

    def _mudar_tier_time(self, t):
        self.tier_time = t
        self.aberto_time = PRIMEIRO
        self.prefs["time_tier"] = t
        self._refazer()

    def _vagas(self, v, quem, editar=False):
        w = Vagas(quem, self.db.sprite_path, editar)
        w.abrir.connect(self._abrir_no_meta)
        w.falta.connect(self.pedir_sprite)
        if editar:
            w.tirar.connect(self.tirar_do_time)
            w.colocar.connect(self._escolher_para_o_time)
        v.addWidget(w)

    def _abrir_no_meta(self, pid):
        self.abrir_pagina(pid)
        self.trocar_aba("Meta")

    def _time(self, v):
        esquerda, direita = self._colunas(v)
        m, meu, tier = self.motor, self.time, self.tier_time
        v = esquerda
        self._titulo(v, "Seu time")
        if meu:
            de_onde = "Lido do jogo. Tire ou coloque quem quiser: as contas mudam na hora." if self.meu_time is None else "Montado por você."
        elif self.meu_time is None:
            de_onde = "Ainda não vi a barra da sua equipe no jogo. Deixe ela aparecer na tela ou coloque os Pokémon aqui."
        else:
            de_onde = "Vazio. Coloque os Pokémon que você quer usar e eu completo o resto."
        v.addWidget(rotulo(de_onde, 12, tema.FRACO))
        self._pilulas(v, [(t, f"Jogar no {t}") for t in ORDEM[:3]], tier, self._mudar_tier_time)
        r = self._contas_do_time()
        meus = meu
        if r and not r.get("erro"):
            quadros = [self._mostrado(i, k) for i, k in zip(r["time"], meus)]
        else:
            quadros = [(m.quem[k][0], m.nome(k), "", m.melhor_nota(m.quem[k][0]), False) for k in meus]
        if r and meus and not r.get("erro"):
            n = r["nota"]
            v.addWidget(Selo(letra(n), f"{DO_TIME[letra(n)]} ({n} de 99)" if len(meus) == TAMANHO else
                             f"{n} de 99, com {len(meus)} de {TAMANHO}", cor_da_nota(n)))
        self._vagas(v, quadros, True)
        fora = [self.db.by_id[int(k)]["name"] for k in self.equipe_jogo if k not in m.quem] if self.meu_time is None else []
        if fora:
            v.addWidget(rotulo(f"{' e '.join(fora)} não entra na conta: não tem moveset de PvP.", 12, tema.FRACO))
        if self.meu_time is None and self.sem_nome:
            v.addWidget(rotulo(("Não reconheci um dos seus" if self.sem_nome == 1 else f"Não reconheci {self.sem_nome} dos seus") +
                               ". Se está desmaiado, eu reconheço quando você curar; ou coloque na vaga.", 12, tema.MEDIO))
        acoes = []
        if self.meu_time is not None:
            acoes.append(("Usar o time do jogo", lambda: self._mudar_time(None), False))
        if meu:
            acoes.append(("Esvaziar", lambda: self._mudar_time([]), False))
            if r and not r.get("erro"):
                acoes.append(("Esconder" if self.aberto_time == "meu" else "O que cada um faz", lambda: self._abrir_detalhes("meu"), False))
        if acoes:
            self._botoes(v, acoes)
        if r is None:
            self._escolha_regioes(direita)
            direita.addWidget(rotulo("Calculando as melhores combinações…", 12, tema.FRACO))
        elif r.get("erro"):
            direita.addWidget(rotulo("Não consegui calcular este time. O erro ficou anotado no log.", 12, tema.RUIM))
        else:
            if self.aberto_time == "meu":
                self._explicacao(v, r["explica"], True)
            if meus:
                self._analise(v, r, meus)
            self._escolha_regioes(direita)
            self._recomendados(direita, r, meus)
            if self.aberto_time == PRIMEIRO and direita is not esquerda and r["grupos"]:
                self._titulo(v, "Por que cada um do primeiro time")
                self._cada_um(v, r["grupos"][0]["times"][0]["explica"])
        fim = direita if direita is not esquerda else v
        fim.addWidget(rotulo(f"As notas juntam o tier e os movesets do fórum oficial ({m.mes}), {m.n_times} times de exemplo e um simulador de "
                             f"duelos no nível 50 contra os {len(m.col[tier])} Pokémon do {tier}. São uma estimativa: o simulador não prevê "
                             "trocas nem sorte. Os textos da estratégia são montados pelo programa a partir dos golpes, itens e duelos de cada time; "
                             "não foram escritos por um jogador. Locais de captura: dados do próprio jogo, de agosto de 2026.",
                             11, tema.FRACO, topo=6))
        if direita is not esquerda:
            esquerda.addStretch(1)
            direita.addStretch(1)

    def _escolha_regioes(self, v):
        atuais = self.regioes
        self._titulo(v, "Completar com Pokémon de")
        self._pilulas(v, [("", "Jogo inteiro")] + [(r, n) for r, (n, _) in texto.REGIOES.items()], atuais or [""], self._marcar_regiao)
        v.addWidget(rotulo(f"Só entram os que dá para capturar em {self._nomes_regioes(atuais)}, e os seus continuam. Região nova em que você "
                           "jogar entra sozinha." if atuais else "Entram todos, mesmo os que você ainda não consegue capturar.", 12, tema.FRACO))

    def _analise(self, v, r, meus):
        a, m = r["analise"], self.motor
        proibidos = [m.nome(k) for k in meus if not any(m.entra(m.sets[i]["k"], self.tier_time) for i in m.opcoes(k, self.tier_time))]
        if proibidos:
            v.addWidget(rotulo(f"Não pode entrar no {self.tier_time}: {', '.join(proibidos)}.", 12, tema.RUIM, True))
        if a["falta"] and len(meus) > 2:        # com um ou dois ainda falta quase tudo
            t = "; ".join(a["falta"])
            v.addWidget(linha("Falta", rotulo(t[0].upper() + t[1:], 12)))
        if a["fracos"]:
            v.addWidget(linha("Fraco a", etiquetas([(t, f"{n} deles") for t, n in a["fracos"][:4]])))
        if a["perde"]:
            nomes = [m.nome(k) for k in a["perde"]]
            v.addWidget(linha("Sofre com", rotulo(", ".join(nomes[:6]) + (f" e mais {len(nomes) - 6}" if len(nomes) > 6 else ""), 12)))
        v.addWidget(linha("Dá conta de", rotulo(f"{a['cobre']} dos {a['total']} Pokémon do {self.tier_time}", 12)))

    def _recomendados(self, v, r, meus):
        m = self.motor
        if not r["grupos"] and len(meus) < TAMANHO:
            v.addWidget(rotulo(f"Não há Pokémon suficientes do {self.tier_time} nessas regiões para completar o time. Marque outra.", 12, tema.MEDIO))
        for g, grupo in enumerate(r["grupos"]):
            self._titulo(v, grupo["titulo"])
            if grupo.get("porque"):
                v.addWidget(rotulo(grupo["porque"], 12, tema.FRACO))
            for j, t in enumerate(grupo["times"]):
                n, qual = t["nota"], (g, j)
                if j:
                    v.addSpacing(10)
                v.addWidget(Selo(letra(n), f"{t['explica']['estilo']} ({n} de 99)", cor_da_nota(n)))
                self._vagas(v, [self._mostrado(i, None, i in t["novos"] and len(t["novos"]) < TAMANHO) for i in t["time"]])
                self._botoes(v, [("Usar este time", lambda t=t: self._mudar_time([m.sets[i]["k"] for i in t["time"]]), True),
                                 ("Esconder" if self.aberto_time == qual else "Por que cada um", lambda q=qual: self._abrir_detalhes(q), False)])
                self._explicacao(v, t["explica"], self.aberto_time == qual)
        if r["trocas"]:
            self._titulo(v, "Trocas que mais ajudam")
            v.addWidget(rotulo("Uma depois da outra. Clique para fazer a troca, junto com as de cima.", 12, tema.FRACO))
            meus = list(meus)
            for sai, entra, n, onde, porque in r["trocas"]:
                antes, k = m.nome(meus[onde]), m.sets[entra]["k"]
                meus[onde] = k
                w = Item(f"{antes}  →  {m.nome(k)}", (), None, f"O time vai a {letra(n)} ({n} de 99)")
                w.clicked.connect(lambda _=0, novo=list(meus): self._mudar_time(novo))
                v.addWidget(w)
                v.addWidget(rotulo(f"{porque} Onde pegar: {self._onde(self._captura(entra))}", 12, tema.FRACO))
        elif not r["grupos"]:
            self._titulo(v, "Nada a melhorar")
            v.addWidget(rotulo("Não achei nenhuma troca que aumente a nota deste time.", 12, tema.FRACO))

    def _abrir_detalhes(self, qual):
        self.aberto_time = None if self.aberto_time == qual else qual
        self._refazer()

    def _explicacao(self, v, e, detalhes):
        """A estratégia e a vantagem sempre; o motivo e o moveset de cada um, quando o jogador abre."""
        for quando, texto_ in e["plano"]:
            v.addWidget(linha(quando, rotulo(texto_, 12)))
        v.addWidget(linha("Vantagem", rotulo(e["vantagem"], 12, tema.BOM)))
        if e["cuidado"]:
            v.addWidget(linha("Cuidado", rotulo(e["cuidado"], 12, tema.MEDIO)))
        pegar = []
        for i in e["novos"]:
            c = self._captura(i)
            pegar.append(f"{self.db.by_id[c[0]]['name']} em {c[2][0]} ({texto.REGIOES[c[1]][0]})" if c else
                         f"{self.motor.nome(self.motor.sets[i]['k'])} não aparece na natureza")
        if pegar:
            v.addWidget(linha("Onde pegar", rotulo("; ".join(pegar) + ".", 12)))
        if detalhes:
            self._cada_um(v, e)

    def _cada_um(self, v, e):
        m = self.motor
        for i, porque in e["cada"]:
            s = m.sets[i]
            v.addWidget(rotulo(f"{m.nome(s['k'])}: {s['e']}", 12, None, True, topo=6))
            v.addWidget(rotulo(porque, 12))
            if i in e["novos"]:
                v.addWidget(rotulo("Onde pegar: " + self._onde(self._captura(i)), 12, tema.CERTO))
            v.addWidget(rotulo("Golpes: " + ", ".join(n for n, _ in m.golpes(i)) + f". Item: {' ou '.join(s['i'])}.", 12, tema.FRACO))

    # ------------------------------------------------------------ aba Meta
    def _meta(self, v, lado, g, d):
        m, pid = self.motor, g["id"]
        finais = [f for f in m.vira(pid) if f != pid]
        if finais:
            compete = m.quem[str(pid)][3] if str(pid) in m.quem else ""
            self._titulo(v, "Ele ainda evolui")
            v.addWidget(rotulo(f"Ele já compete assim, no {compete}. A evolução dele:" if compete else
                               "Para competir, o que conta é a forma final:", 12, tema.FRACO))
            for f in sorted(finais, key=lambda f: -m.melhor_nota(f)):
                n, arq = m.melhor_nota(f), self.db.sprite_path(f)
                if not arq.exists():
                    self.pedir_sprite.emit(f)
                w = Item(self.db.by_id[f]["name"], (), arq, f"Nota {letra(n)}: {FRASE[letra(n)].lower()}")
                w.clicked.connect(lambda _=0, f=f: self._abrir_no_meta(f))
                v.addWidget(w)
        sets = m.movesets(pid)
        if not sets and not finais:
            v.addWidget(rotulo("Não há moveset de PvP para este Pokémon.", 12, tema.FRACO))
            return
        chaves = set(m.chaves(pid))
        if set(self.time) & (chaves | {str(pid)}):
            self._botoes(v, [("Ver no meu time", lambda: self.trocar_aba("Time"), False)])
        elif len(self.time) < TAMANHO:
            self._botoes(v, [("Colocar no meu time", lambda: (self.por_no_time(pid), self.trocar_aba("Time")), False)])
        if not sets:
            return
        if m.quem[str(pid)][3] == "?":
            v.addWidget(rotulo("Lendário fora das listas oficiais: confira no jogo se ele pode entrar no PvP. As notas dele são só do simulador.",
                               12, tema.MEDIO))
        colunas = self._colunas(v)
        for j, i in enumerate(sets):
            self._moveset(colunas[j % 2], i, len(chaves) > 1)
        if colunas[0] is not colunas[1]:
            for c in colunas:
                c.addStretch(1)
        v.addWidget(rotulo(f"Notas de S a F contra os Pokémon do OU, o tier mais forte, em {m.mes}. Movesets do fórum oficial do PokeMMO; "
                           "os calculados usam os golpes de Black 2 e White 2, que no PokeMMO podem ser outros.", 11, tema.FRACO, topo=6))

    def _moveset(self, v, i, com_nome):
        m, s = self.motor, self.motor.sets[i]
        if v.count():
            v.addSpacing(10)
        n = int(m.nota[i])
        v.addWidget(Selo(letra(n), (f"{m.nome(s['k'])}: " if com_nome else "") + s["e"], cor_da_nota(n)))
        v.addWidget(rotulo(f"{FRASE[letra(n)]}, {n} de 99. " + ("Usado nos times de exemplo do fórum." if s["uso"] else "Do fórum oficial." if s["f"] else
                           "Calculado: o fórum não tem moveset dele."), 12, tema.FRACO))
        linhas = []
        for ops in s["g"]:
            for j, nome in enumerate(ops):
                base = re.sub(r"^Hidden Power .*", "Hidden Power", nome)
                g = self.guia.por["golpe"].get((self.guia.golpe_por_nome(base) or ":").split(":")[1])
                if g:
                    tipo = nome.split()[-1] if base != nome and nome.split()[-1] in TYPES else g["tipo"]
                    poder = "70" if base == "Hidden Power" else str(g["poder"] or "–")
                    linhas.append(["ou" if j else "", nome, tipo, g["cat"], poder, str(g["prec"] or "–")])
        v.addWidget(self._tabela(linhas, None, m.quem[s["k"]][2]))
        v.addWidget(linha("Item", " ou ".join(s["i"]) or "–"))
        if s["h"]:
            v.addWidget(linha("Habilidade", s["h"]))
        if s["n"]:
            v.addWidget(linha("Natureza", "; ".join(f"{x} ({self.guia._natureza(self.guia.por['natureza'][x.lower()])})" for x in s["n"][:2])))
        evs = [f"{q} {texto.STATUS[ATRIBUTO[a]]}" for q, a in re.findall(r"(\d+)\s*(HP|Atk|Def|SpA|SpD|Spe)", s["v"])]
        if evs:
            v.addWidget(linha("EVs", ", ".join(evs)))


def calcular(motor, meu, tier, regioes=()):
    """Tudo que a aba Time mostra sobre um time. Roda fora da interface."""
    meu = [k for k in meu if k in motor.quem and motor.opcoes(k, tier)]
    t = motor.ajustar(meu, tier)
    nota = motor.nota_time(t, tier)
    grupos, exp = [], Explicador(motor, tier)
    # Os recomendados só levam quem as regras do tier deixam entrar.
    podem = [i for i in range(len(t)) if motor.entra(motor.sets[t[i]]["k"], tier)]
    if len(podem) < TAMANHO:
        times = motor.recomendar([meu[i] for i in podem], tier, regioes=regioes)
        if times:
            titulo = ("Times recomendados" if not podem else "Times com todos os seus" if len(podem) == len(t) else
                      f"Times com os seus que entram no {tier}")
            grupos.append({"titulo": titulo, "times": times[:4 if len(podem) < 3 else 3]})
    # Com um time já fraco, completar não resolve: mostra também o que dá para montar só com os melhores dele.
    bons = sorted(podem, key=lambda i: -motor.nota[t[i]])[:3 if len(t) == TAMANHO else 2]
    teto = grupos[0]["times"][0]["nota"] if grupos else nota
    if len(podem) >= 3 and teto < 88:
        ficam = [meu[i] for i in sorted(bons)]
        times = motor.recomendar(ficam, tier, 3, regioes)
        if times and times[0]["nota"] > teto + 1:
            nomes = [motor.nome(motor.sets[t[i]]["k"]) for i in sorted(bons)]
            for g in grupos:
                g["times"] = g["times"][:2]
            grupos.append({"titulo": f"Mantendo só {', '.join(nomes[:-1])} e {nomes[-1]}", "times": times})
            saem = [t[i] for i in podem if i not in bons]
            grupos[-1]["porque"] = f"Os outros pesam contra: {exp.fora(saem)}"
    for g in grupos:
        for x in g["times"]:
            seus = [i for i in x["time"] if i not in x["novos"]]
            x["explica"] = exp.time(x["time"], seus, t)
    trocas, agora = [], [motor.sets[i]["k"] for i in t]
    for sai, entra, n, onde in motor.trocas(meu, tier, regioes=regioes):
        agora[onde] = motor.sets[entra]["k"]
        novo = motor.ajustar(agora, tier)
        trocas.append((sai, entra, n, onde, exp.porque(entra, novo, [i for i in novo if i != entra])))
    return {"time": t, "nota": nota, "analise": motor.analise(t, tier) if t else None, "grupos": grupos, "trocas": trocas,
            "explica": exp.time(t, t) if t else None}
