"""Interpreta a imagem do jogo: placas de batalha, nomes, níveis e o local mostrado no HUD.

Trabalha só com pixels. Não lê a memória do jogo nem envia comandos para ele.
"""
import re

import numpy as np
from PIL import Image
from rapidfuzz import fuzz, process

from .system import ocr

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
        strip = [n for x in range(x0 + width // 100 + 1, x0 + width // 18) if (n := _run(light[:, x], y - 1, -1)) >= 5]
        bar = [_run(dark[:, x], y + 1, 1) for x in range(x0 + width // 12, x0 + width // 5, 3)]
        if not strip:
            continue
        height = float(np.median(strip))
        s = min(3.0, max(.6, height / 10))
        # Só a placa do jogador tem a faixa escura alta, onde fica o HP em números.
        res.append({"x0": x0, "x1": x1, "top": max(0, y - 1 - round(11 * s)), "scale": s,
                    "mine": bool(np.median(bar) > 1.4 * height)})
    return res


def white_text(a, zoom, lo=165):
    """Isola o texto branco (contornado) do cenário e devolve preto sobre branco, ampliado."""
    mn = Image.fromarray(a.min(2))
    big = np.asarray(mn.resize((int(mn.width * zoom), int(mn.height * zoom)), Image.BICUBIC)).astype(np.int16)
    v = 255 - np.clip((big - lo) * 255 // (250 - lo), 0, 255).astype(np.uint8)
    return Image.fromarray(np.pad(v, 24, constant_values=255))


def _gender(crop):
    """Ícone de sexo ao lado do nível: rosa (248,104,224) ou azul (88,184,248)."""
    c = crop.astype(np.int16)
    near = lambda rgb, tol: (np.abs(c - rgb).max(2) < tol).sum()
    female, male = near((248, 104, 224), 40), near((88, 184, 248), 26)
    if female >= 6:
        return "f"
    return "m" if 6 <= male <= 200 else ""


LEVEL = re.compile(r"^(.*?)[\s.]*[LNI1l|]\s?[vuy][.,:\s]*([\dOoIlSB]{1,3})\b")
DIGITS = str.maketrans("OoIlSB", "001158")


class Reader:
    def __init__(self, db):
        self.db = db
        self.names = {self._norm(p["name"]): p["id"] for p in db.index if not p["name"].startswith("Nidoran")}
        self.places = [(r, self._norm(n), n) for r, ns in db.locations.items() for n in ns]

    @staticmethod
    def _norm(s):
        return re.sub(r"[^a-z0-9]", "", s.lower().replace("é", "e").replace("♀", "f").replace("♂", "m"))

    def match(self, raw, gender=""):
        n = self._norm(re.sub(r"^\W*(?:\w\s+)?(?:(?:shiny|alpha|brilhante)\s+)*", "", raw, flags=re.I))
        if not n:
            return None
        if fuzz.ratio(n[:7], "nidoran") >= 85 and len(n) <= 9:
            return 29 if gender == "f" else 32
        hit = process.extractOne(n, self.names.keys(), scorer=fuzz.ratio, score_cutoff=80 if len(n) > 5 else 85)
        return self.names[hit[0]] if hit else None

    def read_plate(self, a, p):
        s = p["scale"]
        y1 = max(1, int(p["top"] - 1 * s))
        y0 = max(0, int(y1 - 25 * s))
        crop = a[y0:y1, max(0, int(p["x0"] - 4 * s)):p["x1"]]
        if crop.shape[0] < 8:
            return None
        # O ícone de status à esquerda e o de sexo à direita são coloridos; o texto é branco puro.
        gender = _gender(crop)
        pid = level = None
        raw = ""
        for zoom, lo in ((2.5, 130), (3, 165), (4, 190), (3, 205), (2, 165)):
            m = LEVEL.search(" ".join(ocr(white_text(crop, zoom / s, lo))))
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
                "x": p["x0"], "y": p["top"], "scale": s}

    def battle(self, a):
        found = [r for p in find_plates(a) if (r := self.read_plate(a, p))]
        return ([r for r in found if not r["mine"]], [r for r in found if r["mine"]])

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
        notas = [(fuzz.ratio(n, p), r, nome) for r, p, nome in self.places if len(p) > 6]
        top = max(notas)[0]
        return ({r for s, r, _ in notas if s == top}, max(notas)[2]) if top >= 86 else None
