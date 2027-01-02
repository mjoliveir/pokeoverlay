"""Ponta a ponta no Linux: abre uma janela X11 com uma captura real no lugar do jogo e roda o programa empacotado.

Uso: python tests/e2e_linux.py caminho/do/PokeMMO-Helper  (com um servidor X e um gerenciador de janelas ativos)
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from Xlib import X, display
from Xlib.ext import xtest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
JOGO = """
import sys
from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtGui import QPixmap
a = QApplication(["PokeMMO"])
w = QLabel(); w.setPixmap(QPixmap(sys.argv[1])); w.setWindowTitle("\\u0420okeMM\\u041e"); w.setFixedSize(w.pixmap().size())
w.move(0, 0); w.show(); w.activateWindow(); a.exec()
"""


def janelas(d, nome):
    out, pilha = [], [d.screen().root]
    while pilha:
        j = pilha.pop()
        try:
            pilha += j.query_tree().children
            if j.get_wm_name() == nome and j.get_attributes().map_state == X.IsViewable:
                g, p = j.get_geometry(), d.screen().root.translate_coords(j, 0, 0)
                out.append((p.x, p.y, g.width, g.height))
        except Exception:
            pass
    return out


def espera(f, s=25):
    fim = time.time() + s
    while time.time() < fim:
        if r := f():
            return r
        time.sleep(.3)
    raise SystemExit(f"FALHOU: {f.__doc__ or f}")


def clique(d, x, y, botao=1):
    xtest.fake_input(d, X.MotionNotify, x=x, y=y)
    xtest.fake_input(d, X.ButtonPress, botao)
    xtest.fake_input(d, X.ButtonRelease, botao)
    d.sync()


def main(binario):
    from test_visao import PASTA, imagem
    from PIL import Image
    nome = "full_health_nidoran_female"
    dados = Path(tempfile.mkdtemp())
    f = dados / "jogo.png"
    Image.fromarray(imagem(nome)).crop((0, 0, 1900, 1030)).save(f)
    # Como em distribuições que guardam os certificados em outro lugar: o programa só tem os que leva junto.
    env = {**os.environ, "XDG_DATA_HOME": str(dados), "SSL_CERT_FILE": "/nao/existe.pem", "SSL_CERT_DIR": "/nao/existe"}
    jogo = subprocess.Popen([sys.executable, "-c", JOGO, str(f)], env=env)
    d = display.Display()
    time.sleep(3)
    app = subprocess.Popen([binario], env=env)
    try:
        def icone():
            "o ícone não apareceu sobre o jogo"
            return [j for j in janelas(d, "PokeMMO Helper") if j[2:] == (40, 40)]
        x, y, w, h = espera(icone)[0]
        print("ícone em", (x, y))
        time.sleep(4)
        clique(d, x + 20, y + 20)

        def painel():
            "o painel não abriu"
            return [j for j in janelas(d, "PokeMMO Helper") if j[2] > 300]
        px, py, *_ = espera(painel)[0]
        print("painel em", (px, py))

        def fichas():
            "as fichas do Pokémon DB não chegaram"
            prontas = {int(p.stem) for p in (dados / "PokeOverlay/pokemon").glob("*.json")
                       if json.loads(p.read_text("utf8"))["moves"]}
            return prontas == {29, 120} and prontas         # Nidoran♀ e Staryu, e mais nenhum
        print("leu e baixou:", espera(fichas, 45))
        time.sleep(3)
        clique(d, px + 93, py + 121)        # aba Time

        def times():
            "os times recomendados não apareceram"
            clique(d, px + 170, py + 300, 5)        # roda do mouse: cada desenho só é pedido quando aparece na tela
            n = len([p for p in (dados / "PokeOverlay").rglob("*.png")])
            return n >= 8 and n             # os desenhos de quem foi recomendado, além dos dois da batalha
        print("desenhos dos times:", espera(times, 45))
        time.sleep(2)
        subprocess.run(["import", "-window", "root", "e2e.png"], check=False)
        assert app.poll() is None, "o programa fechou sozinho"
        registro = dados / "PokeOverlay/log.txt"
        erros = [ln for ln in registro.read_text("utf8").splitlines() if " ERROR " in ln]
        assert not erros, erros
        print("TUDO CERTO")
    except BaseException:
        for f in sorted((dados / "PokeOverlay").rglob("*")):
            print(f.relative_to(dados), f.stat().st_size)
        print((dados / "PokeOverlay/log.txt").read_text("utf8")[-4000:])
        subprocess.run(["import", "-window", "root", "e2e.png"], check=False)
        raise
    finally:
        app.terminate()
        jogo.terminate()


if __name__ == "__main__":
    main(sys.argv[1])
