"""Reconhece a equipe do jogador na barra de ícones do jogo, com ou sem batalha.

Cada Pokémon da barra tem uma barrinha de vida embaixo do ícone. Achadas as barrinhas, o ícone fica sempre no mesmo lugar em
relação a elas, e a contagem das cores dele diz qual é o Pokémon.
"""
import json

import numpy as np

from .pokedb import SEED

LARGO, PASSO = 38, 50       # comprimento da barrinha e distância entre um Pokémon e outro, com a interface em 100%
ESCALAS = (1, 1.25, 1.5, 1.75, 2)
VAGAS = 6


class Equipe:
    def __init__(self):
        d = json.loads((SEED / "icones.json").read_text("utf8"))
        self.ids = np.array([int(p) for p in d])
        cores = sorted({tuple(c[:3]) for v in d.values() for c in v})       # em 32 tons, como no DS
        onde = {c: i for i, c in enumerate(cores)}
        # Cor da tela -> cor de ícone igual ou, na falta dela, a um tom de distância.
        todas = np.array(cores, np.int16)
        self.tabela = np.full(32768, -1, np.int16)
        for d3 in sorted(np.ndindex(3, 3, 3), key=lambda p: -sum(abs(x - 1) for x in p)):
            viz = todas + (np.array(d3) - 1)
            ok = ((viz >= 0) & (viz < 32)).all(1)
            self.tabela[viz[ok] @ (1024, 32, 1)] = np.nonzero(ok)[0]
        self.conta = np.zeros((len(d), len(cores)), np.float32)
        for i, v in enumerate(d.values()):
            for r, g, b, n in v:
                self.conta[i, onde[r, g, b]] = n
        self.total = self.conta.sum(1)
        self._antes, self.atual = None, []
        self._faixa = None      # pedaço da tela em que a barra estava: (tamanho da tela, linhas, colunas)

    # ------------------------------------------------------------ imagem
    @staticmethod
    def _barrinhas(a):
        """[(x, y, altura)] de faixas curtas da cor da vida (verde, amarela ou vermelha)."""
        r, g, b = (a[:, :, i].astype(np.int16) for i in range(3))
        mx = np.maximum(np.maximum(r, g), b)
        m = (mx >= 150) & (mx - np.minimum(np.minimum(r, g), b) >= 80) & (b < mx - 60)
        ini = m[:, :-3] & m[:, 1:-2] & m[:, 3:]
        ini[:, 1:] &= ~m[:, :-4]                # aceso aqui, apagado à esquerda
        out = []
        # As pontas são arredondadas: o começo só é reto nas linhas do meio, que são pelo menos duas.
        for y, x in zip(*np.nonzero(ini[:-1] & ini[1:])):
            y, x = int(y), int(x)
            if y and ini[y - 1, x]:
                continue
            cima, baixo = y, y + 1
            while cima > 0 and m[cima - 1, x + 2] and y - cima < 6:
                cima -= 1
            while baixo + 1 < len(m) and m[baixo + 1, x + 2] and baixo - y < 14:
                baixo += 1
            h = baixo - cima + 1
            if not 3 <= h <= 10:
                continue
            # A faixa inteira: a parte cheia, toda da mesma cor, e o resto quase preto.
            s = h / 4
            tira = a[y, x + 1:x + round((LARGO - 2) * s)].astype(np.int16)
            cheia = np.abs(tira - tira[1]).max(1) <= 14
            if len(tira) > 9 and (cheia | (tira.max(1) <= 60)).mean() >= .95:
                out.append((x, cima, h))
        return out

    def _quem(self, a, x, y, s):
        """(número, semelhança) do ícone acima da barrinha que começa em (x, y)."""
        x0, y0, n = round(x + (LARGO / 2 - 16) * s), round(y - 36 * s), round(32 * s)
        if x0 < 0 or y0 < 0 or x0 + n > a.shape[1]:
            return 0, 0.0
        f = max(2, round(4 * s))
        area = a[y0:y0 + n, max(0, x0 - f):x0 + n + f].astype(np.int32) >> 3
        cor = self.tabela[area @ (1024, 32, 1)]
        conta = lambda c: np.bincount(c[c >= 0], minlength=self.conta.shape[1])
        # As cores que também estão dos lados do ícone são do cenário que aparece por trás da barra: não valem para decidir.
        borda = conta(np.concatenate([cor[:, :f], cor[:, -f:]], 1).ravel())
        vale = borda < max(2, .02 * n * 2 * f)
        tela = conta(cor[:, f:-f].ravel())[vale] / (s * s)
        certas = self.conta[:, vale]
        total = certas.sum(1)
        nota = np.minimum(certas, tela).sum(1) / np.maximum(total, 1)
        nota -= .15 * np.minimum(1, np.abs(certas - np.where(certas > 0, tela, 0)).sum(1) / np.maximum(total, 1))     # desempata
        nota[total < .3 * self.total] = 0
        i = np.argsort(-nota)[:2]
        folga = nota[i[0]] - nota[i[1]]
        certo = nota[i[0]] >= .72 and folga >= .04 or nota[i[0]] >= .97 and folga >= .004
        return (int(self.ids[i[0]]) if certo else 0), float(nota[i[0]])

    @staticmethod
    def _vazia(a, x, y, s):
        """Vaga sem Pokémon: o jogo desenha só um contorno tracejado."""
        xs, y0, y1 = round(x - 5 * s), round(y - 30 * s), round(y + 2 * s)
        melhor = 0
        for c in range(xs - 2, xs + 3):
            if 1 <= c < a.shape[1] and y0 >= 0:
                v = a[y0:y1, c].astype(np.int16).mean(1)
                d = np.diff(v)
                forte = d[np.abs(d) > 14]
                melhor = max(melhor, int((np.diff(np.sign(forte)) != 0).sum()))
        return melhor >= 5

    @staticmethod
    def _desmaiado(a, x, y, s):
        """Barrinha toda vazia: uma faixa quase preta, mais escura que a vaga logo acima e logo abaixo dela."""
        x0, x1, h = round(x + 2 * s), round(x + (LARGO - 2) * s), round(4 * s)
        if y - 3 < 0 or y + h + 3 > len(a):
            return False
        faixa = a[y + 1:y + h - 1, x0:x1].astype(np.int16)
        fora = np.concatenate([a[y - 3:y - 1, x0:x1], a[y + h + 1:y + h + 3, x0:x1]]).astype(np.int16)
        return faixa.size > 0 and faixa.max() <= 30 and np.ptp(faixa.reshape(-1, 3), 0).max() <= 8 and (
            np.median(fora.max(2)) >= faixa.max() + 12)

    def ler(self, a):
        """As seis vagas: número do Pokémon, 0 se há alguém que não deu para reconhecer, None se vazia. None se não achou a barra."""
        barras = self._barrinhas(a)
        for x, y, h in barras:
            for s in ESCALAS:
                if abs(h - 4 * s) > 1:
                    continue
                pid, _ = self._quem(a, x, y, s)
                if not pid:
                    continue
                # Achou um: as outras vagas estão alinhadas com ele, para cima e para baixo ou para os lados.
                melhor = None
                for dx, dy in ((0, 1), (1, 0)):
                    vagas = {}
                    for k in range(1 - VAGAS, VAGAS):
                        px, py = round(x + dx * k * PASSO * s), round(y + dy * k * PASSO * s)
                        if px < 0 or py - 36 * s < 0 or py + 4 * s > a.shape[0] or px + LARGO * s > a.shape[1]:
                            continue
                        tem = any(abs(bx - px) <= 1 and abs(by - py) <= 1 for bx, by, _ in barras) or self._desmaiado(a, px, py, s)
                        p = self._quem(a, px, py, s)[0]
                        vagas[k] = p if p else 0 if tem else None if self._vazia(a, px, py, s) else -1
                    # Os que formam a fila de seis em volta do que foi achado: nada de buracos desconhecidos.
                    ini = 0
                    while vagas.get(ini - 1, -1) != -1:
                        ini -= 1
                    fila = [vagas.get(ini + i, -1) for i in range(VAGAS)]
                    fila = [0 if v == -1 else v for v in fila]
                    if melhor is None or sum(bool(v) for v in fila) > sum(bool(v) for v in melhor):
                        melhor = fila
                        m = round(60 * s)
                        onde = (slice(None), slice(max(0, x - m), x + 2 * m)) if dy else (slice(max(0, y - m), y + m), slice(None))
                self.onde = onde
                return melhor
        return None

    # ------------------------------------------------------------ ao longo do tempo
    def atualizar(self, a):
        """Devolve True quando a equipe muda. Só aceita o que for lido igual duas vezes seguidas."""
        vagas = None
        if self._faixa and self._faixa[0] == a.shape:       # a barra quase nunca sai do lugar: olhar só ali é bem mais leve
            vagas = self.ler(a[self._faixa[1]])
        if not vagas:
            vagas = self.ler(a)
            self._faixa = (a.shape, self.onde) if vagas else None
        if not vagas:
            return False
        if vagas != self._antes:
            self._antes = vagas
            return False
        # Quem não deu para reconhecer agora (desmaiado, por exemplo) é quem estava ali, ou quem sumiu se a ordem mudou.
        nova, sumidos = list(vagas), [p for p in self.atual if p and p not in vagas]
        for i, v in enumerate(vagas):
            if v == 0 and i < len(self.atual) and self.atual[i] in sumidos:
                nova[i] = self.atual[i]
                sumidos.remove(nova[i])
        for i, v in enumerate(nova):
            if v == 0 and sumidos:
                nova[i] = sumidos.pop(0)
        mudou = nova != self.atual
        self.atual = nova
        return mudou
