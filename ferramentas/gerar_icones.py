"""Gera pokeoverlay/seed/icones.json: as cores de cada ícone de menu e quantos pontos há de cada uma.

    python ferramentas/gerar_icones.py pasta      (a pasta tem 1.png a 649.png, os ícones de menu de Black e White)

É só a contagem de cores, que basta para reconhecer o Pokémon na barra da equipe. Os desenhos não entram no programa.
"""
import json
import sys
from pathlib import Path

from PIL import Image

SEED = Path(__file__).parents[1] / "pokeoverlay" / "seed"


def main(pasta):
    out = {}
    for pid in range(1, 650):
        arq = Path(pasta) / f"{pid}.png"
        try:
            im = Image.open(arq).convert("RGBA")
        except OSError:
            print("sem ícone:", pid)
            continue
        cores = {}
        for n, (r, g, b, a) in im.getcolors(1024):
            if a > 128:
                c = r >> 3, g >> 3, b >> 3          # o DS tem 32 tons de cada cor; o arredondamento para 256 varia
                cores[c] = cores.get(c, 0) + n
        out[pid] = [[*c, n] for c, n in sorted(cores.items(), key=lambda x: -x[1])]
    (SEED / "icones.json").write_text(json.dumps(out, separators=(",", ":")), "utf8")
    print(len(out), "ícones,", (SEED / "icones.json").stat().st_size, "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
