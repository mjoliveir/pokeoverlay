"""Interpreta a imagem do jogo: placas de batalha, nomes, níveis e o local mostrado no HUD.

Trabalha só com pixels. Não lê a memória do jogo nem envia comandos para ele.
"""
import re
import sys

import numpy as np
from PIL import Image

from .parecido import melhor, ratio
from .system import ocr

LE_COLORIDO = hasattr(sys, "getandroidapilevel")


# ---------------------------------------------------------------- placas de batalha
def _run(col, y, step):
    """Quantas linhas seguidas de `col` são verdadeiras a partir de y, pulando até 8 linhas de contorno."""
    skip = 0
    while 0 <= y < len(col) and not col[y] and skip < 8:
        y, skip = y + step, skip + 1
    n = 0
    while 0 <= y < len(col) and col[y]:
        y, n = y + step, n + 1
    return n


def _pontas(light, y, x0, x1, h):
    """Primeiro e último ponto claro de uma linha da faixa, procurando um pouco além das bordas."""
    m = int(3 * h)
    ini = max(0, x0 - m)
    xs = np.nonzero(light[max(0, y), ini:x1 + m])[0]
    return (ini + int(xs[0]), ini + int(xs[-1])) if len(xs) else None


def find_plates(a):
    """Acha as barras de vida: faixa branca hachurada logo acima de uma faixa cinza-escura lisa."""
    # Canal por canal em bytes: umas dez vezes mais rápido que a.min(2), e isto roda o tempo todo durante o jogo.
    r, g, b = (np.ascontiguousarray(a[:, :, i]) for i in range(3))
    mn, mx = np.minimum(np.minimum(r, g), b), np.maximum(np.maximum(r, g), b)
    dark = (mx <= 66) & (mn >= 28)
    dark &= mx - mn <= 8
    light = mn >= 185
    near = light[:-5] | light[1:-4] | light[2:-3] | light[3:-2]
    m = np.zeros_like(dark)
    m[5:-2] = dark[5:-2] & dark[6:-1] & dark[7:] & near[:-2]
    out = []
    for y in np.nonzero(m.sum(1) >= 60)[0]:
        xs = np.nonzero(m[y])[0]
        for seg in np.split(xs, np.nonzero(np.diff(xs) > 14)[0] + 1):
            x0, x1 = int(seg[0]), int(seg[-1])
            if x1 - x0 < 110 or len(seg) / (x1 - x0) < .6:
                continue
            for p in out:
                if abs(p[2] - y) < 8 and min(x1, p[1]) - max(x0, p[0]) > .5 * (x1 - x0):
                    if x1 - x0 > p[1] - p[0]:
                        p[0], p[1] = x0, x1
                    break
            else:
                out.append([x0, x1, int(y)])
    res = []
    for x0, x1, y in out:
        width = x1 - x0
        # Faixa branca: 10 px em 100% de escala. Medida na ponta esquerda, antes da barra de vida.
        # Na placa flutuante a ponta é um triângulo e só mais adiante a faixa tem a altura inteira.
        medir = lambda a, b: [n for x in range(x0 + a, x0 + b) if (n := _run(light[:, x], y - 1, -1)) >= 5]
        strip = medir(width // 100 + 1, width // 18) or medir(width // 18, width // 6)
        bar = [_run(dark[:, x], y + 1, 1) for x in range(x0 + width // 12, x0 + width // 5, 3)]
        if not strip:
            continue
        height = float(np.median(strip))
        s = min(3.0, max(.6, height / 10))
        # A placa do jogador tem a faixa escura alta, com o HP em números. Em duplas ela pode vir fina: aí o que a
        # distingue é a ponta inclinada na esquerda e o lado reto na direita, ao contrário da do adversário.
        mine = bool(np.median(bar) > 1.4 * height)
        if not mine:
            alto, baixo = (_pontas(light, y - round(k * height), x0, x1, height) for k in (.95, .35))
            if alto and baixo:
                mine = alto[0] - baixo[0] > .3 * height and baixo[1] - alto[1] < .3 * height
        res.append({"x0": x0, "x1": x1, "top": max(0, y - 1 - round(11 * s)), "scale": s, "mine": mine})
    return res


def white_text(a, zoom, lo=165):
    """Isola o texto branco (contornado) do cenário e devolve preto sobre branco, ampliado."""
    mn = Image.fromarray(a.min(2))
    big = np.asarray(mn.resize((int(mn.width * zoom), int(mn.height * zoom)), Image.BICUBIC)).astype(np.int16)
    v = 255 - np.clip((big - lo) * 255 // (250 - lo), 0, 255).astype(np.uint8)
    return Image.fromarray(np.pad(v, 24, constant_values=255))


def _linha_de_texto(crop, s):
    """(topo, base) da linha de letras brancas com contorno escuro mais próxima da barra, ou None."""
    mn = crop.min(2)
    branco, escuro = mn >= 225, mn <= 95
    r = max(2, round(1.6 * s))
    perto = np.zeros_like(escuro)
    for d in range(1, r + 1):
        perto[:, d:] |= escuro[:, :-d]
        perto[:, :-d] |= escuro[:, d:]
    n = (branco & perto).sum(1)
    n = np.convolve(n, np.ones(3) / 3, "same")
    if n.max(initial=0) < 8:
        return None
    # O contorno da própria barra também conta como "branco perto de escuro", mas é uma linha baixa e isolada.
    fortes = n >= max(6, .3 * np.percentile(n, 92))
    faixas, ini = [], None
    for y in range(len(fortes) + 1):
        if y < len(fortes) and fortes[y]:
            ini = y if ini is None else ini
        elif ini is not None:
            faixas.append((ini, y))
            ini = None
    faixas = [f for f in faixas if 7 * s <= f[1] - f[0] <= 40 * s]
    return faixas[-1] if faixas else None


def _gender(crop):
    """Ícone de sexo ao lado do nível: rosa (248,104,224) ou azul (88,184,248)."""
    c = crop.astype(np.int16)
    near = lambda rgb, tol: (np.abs(c - rgb).max(2) < tol).sum()
    female, male = near((248, 104, 224), 40), near((88, 184, 248), 26)
    if female >= 6:
        return "f"
    return "m" if 6 <= male <= max(200, c.shape[0] ** 2 // 3) else ""


LEVEL = re.compile(r"^(.*?)[\s.]*[LNI1l|]\s?[vuy][.,:\s]*([\dOoIlSB]{1,3})\b")
DIGITS = str.maketrans("OoIlSB", "001158")


class Reader:
    def __init__(self, db):
        self.db = db
        self._vistas = []
        self.names = {self._norm(p["name"]): p["id"] for p in db.index if not p["name"].startswith("Nidoran")}
        self.places = [(r, self._norm(n), n) for r, ns in db.locations.items() for n in ns]

    @staticmethod
    def _norm(s):
        return re.sub(r"[^a-z0-9]", "", s.lower().replace("é", "e").replace("♀", "f").replace("♂", "m"))

    def match(self, raw, gender=""):
        n = self._norm(re.sub(r"^\W*(?:\w\s+)?(?:(?:shiny|alpha|brilhante)\s+)*", "", raw, flags=re.I))
        if not n:
            return None
        if ratio(n[:7], "nidoran") >= 85 and len(n) <= 9:
            return 29 if gender == "f" else 32
        return self.names.get(n) or self.names.get(melhor(n, self.names, 80 if len(n) > 5 else 85))

    def read_plate(self, a, p):
        s = p["scale"]
        y1 = max(1, int(p["top"] - 1 * s))
        y0 = max(0, int(y1 - 25 * s))
        x0 = max(0, int(p["x0"] - 4 * s))
        x1 = p["x1"] if p["mine"] else p["x1"] + int(20 * s)      # nome comprido passa do fim da placa
        r1 = self._read(a[y0:y1, x0:x1], p, 1 / s)
        bom = lambda r: bool(r and r["id"] and r["level"])
        # O texto pode ser maior ou ficar mais alto que o normal (celular, zoom da interface, placas flutuantes).
        # Se ele encosta na borda de cima, está cortado: procura onde a linha começa e termina de verdade.
        borda = a[y0:y0 + max(2, int(1.5 * s)), x0:p["x1"]].min(2) >= 225
        if bom(r1) and not 0 < borda.any(0).mean() < .6:
            return r1
        alto = max(0, int(y1 - 62 * s))
        faixa = _linha_de_texto(a[alto:y1 + int(3 * s), x0:x1], s)
        if faixa:
            h = faixa[1] - faixa[0]
            folga = max(2, round(h * .35))
            r2 = self._read(a[max(0, alto + faixa[0] - folga):alto + faixa[1] + folga, x0:x1], p, 15 / h)
            if bom(r2) or not r1:
                return r2
        return r1

    def _read(self, crop, p, ampliar):
        if crop.shape[0] < 8:
            return None
        # O ícone de status à esquerda e o de sexo à direita são coloridos; o texto é branco puro.
        gender = _gender(crop)
        pid = level = None
        raw = ""
        tentativas = [(2.5, 130), (3, 165), (4, 190), (3, 205), (2, 165)]
        # O leitor do Android foi treinado em fotos e prefere a imagem colorida; os outros, preto no branco.
        tentativas.insert(0 if LE_COLORIDO else 5, (2, None))
        for zoom, lo in tentativas:
            z = zoom * ampliar
            img = white_text(crop, z, lo) if lo else Image.fromarray(crop).resize(
                (max(1, int(crop.shape[1] * z)), max(1, int(crop.shape[0] * z))), Image.BICUBIC)
            m = LEVEL.search(" ".join(ocr(img)))
            if not m:
                continue
            n = int(m[2].translate(DIGITS))
            if level is None and 1 <= n <= 100:
                level = n
            name = m[1].strip(" .,-_'\"*•[]|")
            raw = raw or name
            pid = pid or self.match(name, gender)
            if pid and level:
                break
        if not raw:
            return None
        return {"raw": raw, "level": level, "gender": gender, "mine": p["mine"], "id": pid,
                "x": p["x0"], "y": p["top"], "scale": p["scale"]}

    def battle(self, a, ler=None):
        """(adversários, meus). Com `ler(img)` -> [(texto, x0, y0, x1, y1)], os nomes de todas as placas são lidos juntos em
        uma imagem só, e as placas que não mudaram nem são relidas: é o que deixa a leitura leve no celular."""
        placas = find_plates(a)
        if not ler:
            found = [r for p in placas if (r := self.read_plate(a, p))]
        else:
            found = self._juntas(a, placas, ler)
        return ([r for r in found if not r["mine"]], [r for r in found if r["mine"]])

    def _juntas(self, a, placas, ler):
        areas, lidas = [], []
        for p in placas:
            s = p["scale"]
            y0, x0 = max(0, int(p["top"] - 42 * s)), max(0, int(p["x0"]))
            area = a[y0:p["top"], x0:int(p["x1"] + 20 * s)]
            igual = lambda b: b.shape == area.shape and (np.abs(b.astype(np.int16) - area) > 40).any(2).sum() < 4
            areas.append((area, x0, y0))
            lidas.append(next((r for q, b, r in self._vistas if q == (p["x0"], p["top"], p["mine"]) and igual(b)), None))
        falta = [i for i, r in enumerate(lidas) if r is None and areas[i][0].size]
        if falta:
            folga = 12
            junta = np.full((sum(areas[i][0].shape[0] + folga for i in falta), max(areas[i][0].shape[1] for i in falta), 3),
                            96, np.uint8)
            tops, y = {}, 0
            for i in falta:
                area = areas[i][0]
                junta[y:y + area.shape[0], :area.shape[1]] = area
                tops[i] = y
                y += area.shape[0] + folga
            linhas = ler(junta)
            for i in falta:
                area, x0, y0 = areas[i]
                suas = [(t, lx0 + x0, ly0 - tops[i] + y0, lx1 + x0, ly1 - tops[i] + y0) for t, lx0, ly0, lx1, ly1 in linhas
                        if tops[i] <= (ly0 + ly1) / 2 < tops[i] + area.shape[0]]
                lidas[i] = self._da_tela(a, placas[i], suas) or self.read_plate(a, placas[i])
        self._vistas = [((p["x0"], p["top"], p["mine"]), area.copy(), r) for p, (area, _, _), r in zip(placas, areas, lidas)
                        if r and r["raw"] and r["level"]]
        return [r for r in lidas if r]

    def _da_tela(self, a, p, linhas):
        """Lê a placa pela linha de texto que está logo acima dela, se for um nome conhecido com nível."""
        s = p["scale"]
        perto = [ln for ln in linhas if p["top"] - 45 * s < (ln[2] + ln[4]) / 2 < p["top"] + 2 * s
                 and p["x0"] < (ln[1] + ln[3]) / 2 < p["x1"] + 20 * s and LEVEL.search(ln[0])]
        if not perto:
            return None
        texto, x0, y0, x1, y1 = max(perto, key=lambda ln: ln[4])
        m, h = LEVEL.search(texto), y1 - y0
        nivel = int(m[2].translate(DIGITS))
        gender = _gender(a[max(0, y0 - h // 3):y1 + h // 3, max(0, x0):x1 + 2 * h])
        nome = m[1].strip(" .,-_'\"*•[]|")
        pid = self.match(nome, gender)
        if not pid or not 1 <= nivel <= 100:
            return None
        return {"raw": nome, "level": nivel, "gender": gender, "mine": p["mine"], "id": pid, "x": p["x0"], "y": p["top"],
                "scale": s}

    def region(self, a):
        """(regiões possíveis, nome do local) lidos do canto superior esquerdo do HUD."""
        crop = a[:min(80, a.shape[0]), :min(420, a.shape[1])]
        linha, sem_icone = crop[:32, 8:260], crop[:32, 22:260]
        # Um número trocado muda a região, então vale o primeiro local lido igual duas vezes.
        votos = {}
        for area, zoom, lo in ((crop, 3, 200), (crop, 4, 200), (linha, 3, 170), (crop, 3, 140), (linha, 4, 170),
                               (crop, 2.5, 170), (linha, 2.5, 200), (sem_icone, 4, 150), (sem_icone, 3, 190)):
            for line in ocr(white_text(area, zoom, lo))[:3]:
                achou = self._place(line)
                if achou:
                    votos[achou[1]] = votos.get(achou[1], 0) + 1
                    if votos[achou[1]] == 2:
                        return achou
                    unico = achou
                    break
        return unico if len(votos) == 1 else (set(), "")

    def _place(self, line):
        # "ROTA" é a etiqueta do tipo de local e o número depois dela é o do canal; por isso só vale "Route".
        rota = re.search(r"\b\w?r?oute\s+(\d{1,3})(?![\d'.,:;]*\d)\b", line, re.I)
        if rota:
            n = f"route{rota[1]}"
        else:
            head = re.split(r"\s+(?:ch[ao]?\b|rota\b|cidade\b|[·•|])", line, flags=re.I)[0]
            n = self._norm(re.sub(r"^(?:\W*\b\w{1,2}\b\W+)+", "", head))
            if len(n) < 5 or n.startswith("route"):
                return None
        exato = [(r, nome) for r, p, nome in self.places if p == n]
        if exato or rota:
            return ({r for r, _ in exato}, exato[0][1]) if exato else None
        notas = [(ratio(n, p), r, nome) for r, p, nome in self.places if len(p) > 6]
        top = max(notas)[0]
        return ({r for s, r, _ in notas if s == top}, max(notas)[2]) if top >= 86 else None

    # ------------------------------------------------------------ celular
    # O tamanho e a posição dos textos mudam de aparelho para aparelho, então aqui a leitura parte do texto da tela
    # inteira, com a posição de cada linha: [(texto, x0, y0, x1, y1)].
    def region_lines(self, linhas, altura):
        """Como region(): o local é a linha mais alta, no terço de cima, que é um nome de local conhecido."""
        for texto, _, y0, _, _ in sorted((ln for ln in linhas if ln[2] < altura * .34), key=lambda ln: ln[2]):
            achou = self._place(texto)
            if achou:
                return achou
        return set(), ""

    def battle_lines(self, a, linhas):
        """Como battle(), para quando as barras não são achadas pelo desenho: parte de "Nome Lv. N" com faixa clara embaixo."""
        out = []
        for texto, x0, y0, x1, y1 in linhas:
            m = LEVEL.search(texto)
            h = y1 - y0
            if not m or h < 8:
                continue
            nivel = int(m[2].translate(DIGITS))
            gender = _gender(a[max(0, y0 - h // 3):y1 + h // 3, max(0, x0):x1 + 2 * h])
            pid = self.match(m[1].strip(" .,-_'\"*•[]|"), gender)
            abaixo = a[y1:y1 + 2 * h, max(0, x0):x1]
            if not pid or not 1 <= nivel <= 100 or not abaixo.size:
                continue
            claras = (abaixo.min(2) >= 170).mean(1) > .5
            if claras.sum() < max(3, h // 8):
                continue
            meio = a.shape[1] / 2
            out.append({"raw": m[1].strip(), "level": nivel, "gender": gender, "id": pid, "x": x0, "y": y0,
                        "scale": h / 20, "mine": (x0 + x1) / 2 > meio and y0 > a.shape[0] * .3})
        return [r for r in out if not r["mine"]], [r for r in out if r["mine"]]
