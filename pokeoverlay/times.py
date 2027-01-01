"""O motor das abas Meta e Time: nota dos movesets e montagem do melhor time com os Pokémon escolhidos.

Cada moveset já vem com uma nota e com o resultado do duelo dele contra todo mundo dos três tiers (ver ferramentas/gerar_meta.py).
Aqui só se combina isso: um time é bom quando os seis são bons, quando alguém responde a cada adversário comum, quando as funções
estão cobertas e quando as fraquezas de tipo não se repetem.
"""
import json
import re

import numpy as np

from .pokedb import CHART, SEED, TYPES
from .tier import ORDEM

LETRAS = [(88, "S"), (75, "A"), (62, "B"), (50, "C"), (38, "D"), (26, "E"), (0, "F")]
COR = {"S": "bom", "A": "bom", "B": "certo", "C": "medio", "D": "medio", "E": "ruim", "F": "ruim"}
TAMANHO = 6
REF = {"OU": 86, "UU": 68, "NU": 55}         # nota de um moveset muito bom naquele tier
IMUNE = {"Levitate": "Ground", "Flash Fire": "Fire", "Water Absorb": "Water", "Dry Skin": "Water", "Storm Drain": "Water",
         "Volt Absorb": "Electric", "Motor Drive": "Electric", "Lightning Rod": "Electric", "Lightningrod": "Electric",
         "Sap Sipper": "Grass"}
# Funções que um time precisa: (letras em que procurar, peso, como se chama quando falta)
FUNCOES = [("r", .2, "quem use Stealth Rock"), ("l", .2, "quem tire as armadilhas (Rapid Spin ou Defog)"),
           ("p", .1, "um golpe de prioridade"), ("x", .1, "um Pokémon bem rápido"), ("D", .1, "quem aguente golpes físicos"),
           ("E", .1, "quem aguente golpes especiais"), ("F", .07, "um atacante físico forte"), ("M", .07, "um atacante especial forte"),
           ("v", .06, "U-turn ou Volt Switch para trocar sem perder a vez")]
LETRAS_FUNCAO = "rkl vpxucwsDEFM".replace(" ", "")
ESTILOS = [("Equilibrado", ""), ("Ofensivo", "xupFM"), ("Defensivo", "DEcws")]
# Nota final: de 0 a 1 para 0 a 99. Calibrado com os times de exemplo do fórum (ver tests/test_times.py).
PESOS = (.42, .28, .17, .13)
CURVA = ([0, .30, .45, .58, .68, .76, .83, .90, 1], [0, 8, 26, 44, 60, 74, 86, 95, 99])


def letra(nota):
    return next(t for m, t in LETRAS if nota >= m)


class Motor:
    def __init__(self):
        d = json.loads((SEED / "meta.json").read_text("utf8"))
        self.mes, self.quem, self.sets, self.finais, self.n_times = d["mes"], d["quem"], d["sets"], d["finais"], d["times"]
        self.alvos = d["alvos"]                         # [tier, chave, peso]
        n = len(self.sets)
        self.duelos = np.frombuffer((SEED / "duelos.bin").read_bytes(), np.uint8).reshape(n, -1).astype(np.float32) / 255
        self.onde = json.loads((SEED / "onde.json").read_text("utf8"))         # {número: {região: [lugar, jeito, nível, nível, chance]}}
        antes = {}
        for p, finais in self.finais.items():
            for f in finais:
                antes.setdefault(f, []).append(int(p))
        # De quais números cada um pode vir: ele mesmo ou uma forma anterior que se captura e evolui.
        self.vem = {pid: [pid] + [p for p in antes.get(pid, []) if p != pid] for pid in {q[0] for q in self.quem.values()}}
        self.linhas = {}
        for i, s in enumerate(self.sets):
            self.linhas.setdefault(s["k"], []).append(i)
        self.nota = np.array([s["nota"] for s in self.sets], np.float32)
        self.funcao = np.array([[c in s["p"] for c in LETRAS_FUNCAO] for s in self.sets], np.float32)
        self.num = np.array([self.quem[s["k"]][0] for s in self.sets])
        self.nivel = np.array([self._nivel(s["k"]) for s in self.sets])
        fraco = np.zeros((n, len(TYPES)), np.float32)   # +1 fraco, -1 resiste ou é imune
        for i, s in enumerate(self.sets):
            for j, t in enumerate(TYPES):
                m = 1.0
                for x in self.quem[s["k"]][2]:
                    m *= CHART[t].get(x, 1)
                if IMUNE.get(s["h"]) == t:
                    m = 0
                fraco[i, j] = 1.3 if m >= 4 else 1 if m > 1 else -1 if m < 1 else 0
        self.fraco = fraco
        self.col = {t: np.array([i for i, a in enumerate(self.alvos) if a[0] == t]) for t in REF}
        self.peso = {t: np.array([self.alvos[i][2] for i in c], np.float32) for t, c in self.col.items()}
        self.contra = {t: self.duelos[:, c].copy() for t, c in self.col.items()}        # só os adversários daquele tier

    def _nivel(self, k):
        """Posição do tier dele em ORDEM; -1 para os lendários que não estão em lista nenhuma."""
        t = self.quem[k][3]
        return -1 if t == "?" else ORDEM.index(t)

    # ------------------------------------------------------------ Pokémon e movesets
    def chaves(self, pid):
        """Um número pode ter mais de uma ficha: o Rotom e as formas dele."""
        return [k for k in ([str(pid)] + ([k for k in self.quem if k.startswith("Rotom-")] if pid == 479 else [])) if k in self.linhas]

    def nome(self, k): return self.quem[k][1]

    def movesets(self, pid):
        """Índices dos movesets deste Pokémon, do melhor para o pior."""
        return sorted((i for k in self.chaves(pid) for i in self.linhas[k]), key=lambda i: -self.nota[i])

    def melhor_nota(self, pid):
        m = self.movesets(pid)
        return int(self.nota[m[0]]) if m else 0

    def vira(self, pid):
        """Até onde ele evolui: [números]. Ele mesmo, se já está no fim."""
        return [f for f in self.finais.get(str(pid), [pid]) if self.chaves(f)] or [pid]

    def captura(self, pid, regioes=()):
        """Onde pegar: (número de quem se captura, região, [lugar, jeito, nível, nível, chance]) ou None.

        Com `regioes`, só nelas, na ordem dada; sem, em qualquer uma."""
        achados = [(r, p, d) for p in self.vem.get(pid, [pid]) for r, d in self.onde.get(str(p), {}).items() if not regioes or r in regioes]
        if not achados:
            return None
        r, p, d = max(achados, key=lambda x: (-list(regioes).index(x[0]) if regioes else 0, float(x[2][4].rstrip("%") or 0)))
        return p, r, d

    def entra(self, k, tier):
        """Se as regras do tier aceitam este Pokémon: cada tier só recebe os dele e os de baixo."""
        return self._nivel(k) >= ORDEM.index(tier)

    def opcoes(self, k, tier):
        """Movesets com que um Pokémon escolhido pode jogar, já evoluído."""
        # Alguns jogam sem evoluir, como Chansey e Porygon2: valem eles mesmos e a evolução.
        fichas = [k] if not k.isdigit() else list(dict.fromkeys(
            ([k] if self.quem[k][3] else []) + [c for p in self.vira(int(k)) for c in self.chaves(p)]))
        todas = [i for c in fichas for i in self.linhas.get(c, [])]
        return [i for i in todas if self.entra(self.sets[i]["k"], tier)] or todas

    # ------------------------------------------------------------ nota do time
    def _pontos(self, t, tier):
        """Notas de vários times de uma vez. `t` é uma matriz de índices: um time por linha."""
        t = np.atleast_2d(t)
        nota = np.minimum(1.06, self.nota[t] / REF[tier])
        qualidade = .75 * nota.mean(1) + .25 * nota.min(1)
        um = dois = 0                       # a melhor e a segunda melhor resposta a cada adversário
        for i in range(t.shape[1]):
            d = self.contra[tier][t[:, i]]
            dois = np.maximum(dois, np.minimum(um, d))
            um = np.maximum(um, d)
        resposta = .62 * um + .38 * dois
        cobre = np.clip((resposta - .3) / .5, 0, 1) @ self.peso[tier] / self.peso[tier].sum()
        tem = self.funcao[t].max(1)
        papeis = sum(p * tem[:, LETRAS_FUNCAO.index(c)] for c, p, _ in FUNCOES)
        f = self.fraco[t]
        sobra = np.where(f > 0, f, 0).sum(1) - np.where(f < 0, 1, 0).sum(1)
        tipos = 1 - np.minimum(1, np.maximum(0, sobra).sum(1) / 9)
        return qualidade, cobre, papeis, tipos

    def _total(self, t, tier, gosto=""):
        partes = self._pontos(t, tier)
        x = sum(p * v for p, v in zip(PESOS, partes))
        n = np.interp(x, *CURVA)
        if gosto:       # só para a busca: puxa para o estilo pedido, sem entrar na nota mostrada
            n = n + 2.4 * self.funcao[t][:, :, [LETRAS_FUNCAO.index(c) for c in gosto]].sum(2).mean(1)
        return n

    def nota_time(self, t, tier):
        return round(float(self._total(np.array([t]), tier)[0])) if t else 0

    def ajustar(self, escolhidos, tier):
        """O melhor moveset (e a melhor evolução) de cada escolhido, pensando no conjunto."""
        ops = [o for k in escolhidos if (o := self.opcoes(k, tier))]
        t = [max(o, key=lambda i: self.nota[i]) for o in ops]
        if not t:
            return t
        # Mexe em dois de cada vez: um moveset pior sozinho pode ser o melhor quando outro também muda.
        pares = [(i, j) for i in range(len(ops)) for j in range(i, len(ops)) if i < j or len(ops) == 1]
        for _ in range(6):
            lote = [t]
            for i, j in pares:
                for a in ops[i]:
                    for b in ops[j] if i != j else [None]:
                        n = list(t)
                        n[i] = a
                        if i != j:
                            n[j] = b
                        lote.append(n)
            v = self._total(np.array(lote), tier)
            k = int(v.argmax())
            if v[k] <= v[0] + 1e-4:
                break
            t = lote[k]
        return t

    # ------------------------------------------------------------ busca dos melhores times
    def _candidatos(self, tier, regioes=()):
        n = ORDEM.index(tier)
        ok = (self.nivel >= n) & (self.nivel < min(n + 2, len(ORDEM) - 1)) & np.array([s["f"] == 1 for s in self.sets])
        if regioes:
            ok &= np.isin(self.num, [p for p in self.vem if self.captura(p, regioes)])
        return np.nonzero(ok)[0]

    def _completar(self, fixos, tier, gosto="", cand=None, largura=9):
        """Busca em feixe: a cada vaga, guarda só os times parciais mais promissores."""
        feixe = [tuple(fixos)]
        for _ in range(TAMANHO - len(fixos)):
            novos = {}
            for t in feixe:
                usados = self.num[list(t)] if t else []
                livres = cand[~np.isin(self.num[cand], usados)]
                lote = np.empty((len(livres), len(t) + 1), int)
                lote[:, :-1], lote[:, -1] = t, livres
                v = self._total(lote, tier, gosto)
                for i in np.argsort(-v)[:largura]:
                    novos.setdefault(tuple(sorted(lote[i])), (float(v[i]), tuple(int(x) for x in lote[i])))
            feixe = [t for _, t in sorted(novos.values(), key=lambda x: -x[0])[:largura]]
        return feixe

    def recomendar(self, escolhidos, tier, quantos=4, regioes=()):
        """Times completos que mantêm os escolhidos: [{"nota", "estilo", "time", "novos"}], os melhores primeiro.

        Com `regioes`, os outros são só os que dá para capturar nelas."""
        fixos = self.ajustar(escolhidos[:TAMANHO], tier)
        if len(fixos) >= TAMANHO:
            return []
        achados, cand = [], self._candidatos(tier, regioes)
        if len(set(self.num[cand]) - set(self.num[fixos] if fixos else [])) < TAMANHO - len(fixos):
            return []
        for estilo, gosto in ESTILOS:
            for t in self._completar(fixos, tier, gosto, cand):
                achados.append((self.nota_time(list(t), tier), estilo, t))
        prontos = {}

        def acertar(t):
            """Com todos definidos, revê o moveset de cada um: é a mesma conta de quando o jogador usa este time."""
            if t not in prontos:
                n = self.ajustar([self.sets[i]["k"] for i in t], tier)
                prontos[t] = (self.nota_time(n, tier), n)
            return prontos[t]
        vagas, out = TAMANHO - len(fixos), []
        melhor = {e: max((a for a in achados if a[1] == e), key=lambda a: a[0]) for e, _ in ESTILOS}
        fila = list(melhor.values()) + sorted(achados, key=lambda a: -a[0])
        for n, estilo, t in fila:
            quem = {int(self.num[i]) for i in t}
            if all(len(quem - o["_q"]) >= min(2, vagas) for o in out):
                n, t = acertar(t)
                out.append({"nota": n, "estilo": estilo, "time": t, "novos": t[len(fixos):], "_q": quem})
            if len(out) == quantos:
                break
        return sorted(out, key=lambda o: -o["nota"])

    def trocas(self, escolhidos, tier, quantas=3, regioes=()):
        """Trocas em sequência, cada uma a que mais aumenta a nota: [(sai, entra, nota depois, posição)].

        Quem não pode entrar no tier sai primeiro, mesmo que a nota caia."""
        chaves = [k for k in escolhidos[:TAMANHO] if self.opcoes(k, tier)]
        t, out = self.ajustar(chaves, tier), []
        cand, intocaveis = self._candidatos(tier, regioes), set()
        while len(out) < quantas:
            atual, melhor = self.nota_time(t, tier), None
            proibidos = [i for i, m in enumerate(t) if not self.entra(self.sets[m]["k"], tier)]
            if len(t) < 2 and not proibidos:
                break
            for i in proibidos or range(len(t)):
                if i in intocaveis:
                    continue
                livres = cand[~np.isin(self.num[cand], self.num[t])]
                if not len(livres):
                    continue
                lote = np.repeat([t], len(livres), 0)
                lote[:, i] = livres
                v = self._total(lote, tier)
                j = int(v.argmax())
                if melhor is None or v[j] > melhor[0]:
                    melhor = (float(v[j]), i, int(livres[j]))
            if melhor is None or not proibidos and round(melhor[0]) < atual + 2:
                break
            _, i, novo = melhor
            sai = t[i]
            chaves[i] = self.sets[novo]["k"]
            t = self.ajustar(chaves, tier)
            novo = t[i]
            intocaveis.add(i)
            out.append((sai, novo, self.nota_time(t, tier), i))
        return out

    # ------------------------------------------------------------ explicação
    def analise(self, t, tier):
        """O que o time tem de bom e o que falta: {"falta": [...], "fracos": [(tipo, quantos)], "perde": [nomes], "vence": [nomes]}."""
        tem = self.funcao[t].max(0)
        falta = [nome for c, _, nome in FUNCOES if not tem[LETRAS_FUNCAO.index(c)]]
        f = self.fraco[t]
        fracos = [(TYPES[j], int((f[:, j] > 0).sum())) for j in range(len(TYPES))
                  if (f[:, j] > 0).sum() >= 2 and (f[:, j] > 0).sum() > (f[:, j] < 0).sum() + 1]
        d = self.contra[tier][t].max(0)
        ordem = [int(i) for i in np.argsort(d) if d[i] < .5]
        ordem.sort(key=lambda i: d[i] - .02 * self.peso[tier][i])
        perde = [self.alvos[self.col[tier][i]][1] for i in ordem]
        return {"falta": falta, "fracos": sorted(fracos, key=lambda x: -x[1]), "perde": perde,
                "cobre": int((d >= .5).sum()), "total": len(d)}

    def golpes(self, i):
        """Os golpes do moveset: [(nome que se mostra, nome para abrir a página)]."""
        return [(" ou ".join(g), re.sub(r"^Hidden Power .*", "Hidden Power", g[0])) for g in self.sets[i]["g"]]
