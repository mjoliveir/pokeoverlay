"""Desenha batalhas em tamanhos de tela de celular, com a geometria das placas do jogo (sem usar a arte dele)."""
import random

from PIL import Image, ImageDraw, ImageFont

FONTES = ["/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "NotoSans-Bold.ttf", "C:/Windows/Fonts/segoeuib.ttf"]


def _fonte(px):
    for f in FONTES:
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            pass
    raise OSError("falta uma fonte Noto Sans Bold")


def _placa(d, x, y, k, tipo):
    """Faixa branca hachurada sobre faixa escura; medidas em pixels do jogo a 100%."""
    P = lambda *ps: [(x + a * k, y + b * k) for a, b in ps]
    w = 298
    if tipo == "adv":
        d.polygon(P((0, 0), (295, 0), (306, 12), (0, 12)), fill=(96, 96, 96))
        d.polygon(P((0, 1), (294, 1), (303, 11), (0, 11)), fill=(252, 252, 252))
        d.polygon(P((0, 12), (304, 12), (302, 19), (0, 19)), fill=(48, 48, 48))
    else:
        alto = 32 if tipo == "meu" else 19
        d.polygon(P((11, 0), (w, 0), (w, 12), (0, 12)), fill=(96, 96, 96))
        d.polygon(P((12, 1), (w, 1), (w, 11), (3, 11)), fill=(252, 252, 252))
        d.polygon(P((22 if tipo == "meu" else 2, 12), (w, 12), (w, alto), (4, alto)), fill=(48, 48, 48))
    for i in range(18, 290, 9):
        d.line(P((i, 2), (i + 6, 10)), fill=(226, 226, 226), width=max(1, round(k * .7)))
    d.rectangle([x + 45 * k, y + 3.5 * k, x + 200 * k, y + 8 * k], fill=(80, 190, 110), outline=(70, 70, 70))


def tela(largura, altura, k, texto, lados, local="Route 110", semente=0):
    """lados: [(tipo, x, y, nome, nível, sexo)], com x < 0 para encostar na direita; tipo é adv, meu ou fina."""
    r = random.Random(semente)
    im = Image.new("RGB", (largura // 24 + 1, altura // 24 + 1))
    im.putdata([tuple(v + r.randint(-14, 14) for v in (96, 142, 104)) for _ in range(im.width * im.height)])
    im = im.resize((largura, altura), Image.NEAREST)
    d = ImageDraw.Draw(im)
    borda = dict(fill="white", stroke_fill=(47, 47, 47))
    f = _fonte(round(texto * k))
    for tipo, x, y, nome, nivel, sexo in lados:
        x = largura - round(298 * k) if x < 0 else x
        _placa(d, x, y, k, tipo)
        t = f"{nome} Lv. {nivel}"
        tx, base = x + 44 * k, y - 5 * k
        d.text((tx, base), t, font=f, anchor="ls", stroke_width=max(1, round(k)), **borda)
        gx, raio = tx + f.getlength(t) + 8 * k, 4 * k
        cor = (248, 104, 224) if sexo == "f" else (88, 184, 248)
        d.ellipse([gx, base - 12 * k, gx + 2 * raio, base - 12 * k + 2 * raio], outline=cor, width=max(2, round(2 * k)))
        d.line([gx + raio, base - 4 * k, gx + raio, base], fill=cor, width=max(2, round(2 * k)))
    d.text((60 * k, 14 * k), local, font=_fonte(round(20 * k)), stroke_width=max(1, round(k)), **borda)
    return im


def casos():
    """nome -> (imagem, adversários, meus)"""
    out = {}
    telas = [("hd_deitado", 1600, 720, 1.5), ("fhd_deitado", 2400, 1080, 2), ("fhd_grande", 2400, 1080, 2.6),
             ("em_pe", 1080, 2400, 1.8), ("tablet", 1920, 1200, 2), ("pequeno", 1280, 720, 1)]
    for i, (nome, w, h, k) in enumerate(telas):
        for texto in (16, 20):
            um = [("adv", 0, int(h * .22), "Minun", 14, "m"), ("meu", -1, int(h * .55), "Grovyle", 22, "f")]
            dois = [("adv", 0, int(h * .18), "Swampert", 79, "m"), ("adv", 0, int(h * .34), "Pachirisu", 40, "f"),
                    ("fina", -1, int(h * .55), "Relicanth", 76, "m"), ("fina", -1, int(h * .72), "Shelgon", 23, "f")]
            for tipo, lados in (("simples", um), ("dupla", dois)):
                e = lambda adv: sorted(f"{n} {v}{s}" for t, _, _, n, v, s in lados if (t == "adv") == adv)
                out[f"{nome}_{texto}_{tipo}"] = (tela(w, h, k, texto, lados, semente=i), e(True), e(False))
    return out
