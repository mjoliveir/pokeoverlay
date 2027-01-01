"""Linux (X11 ou XWayland): acha a janela do jogo, captura a imagem dela e lê texto com o Tesseract embutido."""
import os
import threading
from pathlib import Path

import numpy as np
import tesserocr
from PIL import Image
from Xlib import X, Xatom, display, error
from Xlib.protocol import event

TESSDATA = str(Path(__file__).parent.parent / "seed" / "tessdata")
_por_thread = threading.local()        # nem o Xlib nem o Tesseract podem ser divididos entre threads
CIRILICO = str.maketrans("РОКЕМоеркм", "POKEMoepkm")


def _tela():
    if not hasattr(_por_thread, "d"):
        _por_thread.d = display.Display()
        _por_thread.d.set_error_handler(lambda *_: None)     # janelas somem a qualquer momento; não é falha
    return _por_thread.d


def _prop(janela, nome, tipo=X.AnyPropertyType):
    try:
        p = janela.get_full_property(_tela().intern_atom(nome), tipo)
        return p.value if p else None
    except error.XError:
        return None


def _titulo(janela):
    v = _prop(janela, "_NET_WM_NAME")
    if v is None:
        v = _prop(janela, "WM_NAME") or b""
    return v.decode("utf8", "replace") if isinstance(v, bytes) else str(v)


def _exe(pid):
    try:
        return os.readlink(f"/proc/{pid}/exe")
    except OSError:
        return ""


def find_game():
    """(id da janela, caminho do executável) do PokeMMO, ou (None, '')."""
    d = _tela()
    ids = _prop(d.screen().root, "_NET_CLIENT_LIST")
    achadas = []
    for i in (ids if ids is not None else []):
        j = d.create_resource_object("window", int(i))
        pid = _prop(j, "_NET_WM_PID")
        pid = int(pid[0]) if pid is not None and len(pid) else 0
        if pid == os.getpid():
            continue
        exe = _exe(pid) if pid else ""
        try:
            classe = " ".join(j.get_wm_class() or ()).lower()
        except error.XError:
            continue
        # O título do jogo usa letras cirílicas parecidas com as latinas; páginas do navegador não batem por inteiro.
        if (os.path.basename(exe).lower() in ("pokemmo", "pokemmo-debug") or ("pokemmo" in classe and "helper" not in classe)
                or _titulo(j).translate(CIRILICO).strip().lower() == "pokemmo"):
            r = client_rect(int(i))
            achadas.append((r[2] * r[3] if r else 0, int(i), exe))
    return max(achadas)[1:] if achadas else (None, "")


def client_rect(hwnd):
    """(x, y, largura, altura) da janela do jogo em pixels físicos, ou None se minimizada/fechada."""
    d = _tela()
    try:
        j = d.create_resource_object("window", hwnd)
        if j.get_attributes().map_state != X.IsViewable:
            return None
        g = j.get_geometry()
        p = d.screen().root.translate_coords(j, 0, 0)
    except (error.XError, AttributeError):
        return None
    return (p.x, p.y, g.width, g.height) if g.width > 200 and g.height > 200 else None


def capture(hwnd):
    r = client_rect(hwnd)
    if not r:
        return None
    d = _tela()
    x, y, w, h = r
    s = d.screen()
    # Só dá para ler a parte da janela que está dentro da tela.
    x0, y0 = max(0, -x), max(0, -y)
    x1, y1 = min(w, s.width_in_pixels - x), min(h, s.height_in_pixels - y)
    if x1 - x0 < 200 or y1 - y0 < 200:
        return None
    out = np.zeros((h, w, 3), np.uint8)
    j = d.create_resource_object("window", hwnd)
    faixa = 256         # em faixas, para caber no tamanho máximo de resposta do servidor X
    try:
        for yy in range(y0, y1, faixa):
            n = min(faixa, y1 - yy)
            im = j.get_image(x0, yy, x1 - x0, n, X.ZPixmap, 0xffffffff)
            dados = im.data if isinstance(im.data, bytes) else im.data.encode("latin1")
            out[yy:yy + n, x0:x1] = np.frombuffer(dados, np.uint8).reshape(n, x1 - x0, 4)[:, :, 2::-1]
    except (error.XError, AttributeError, ValueError):
        return None
    return out


def foreground():
    v = _prop(_tela().screen().root, "_NET_ACTIVE_WINDOW", Xatom.WINDOW)
    return int(v[0]) if v is not None and len(v) else 0


def ocr(img):
    if not hasattr(_por_thread, "tess"):
        _por_thread.tess = tesserocr.PyTessBaseAPI(path=TESSDATA, lang="eng", psm=tesserocr.PSM.SINGLE_BLOCK)
        _por_thread.tess.SetVariable("debug_file", "/dev/null")
    t = _por_thread.tess
    t.SetImage(img if isinstance(img, Image.Image) else Image.fromarray(img))
    t.SetSourceResolution(200)
    return [ln.strip() for ln in t.GetUTF8Text().splitlines() if ln.strip()]


def accept_focus(widget, on):
    """O painel não recebe o teclado, para clicar nele não tirar o foco do jogo; a busca liga só enquanto se digita."""
    from PySide6.QtCore import Qt
    j = widget.windowHandle()
    if j:
        j.setFlag(Qt.WindowDoesNotAcceptFocus, not on)
        if on:
            j.requestActivate()


def give_focus(hwnd):
    d = _tela()
    j, raiz = d.create_resource_object("window", hwnd), d.screen().root
    ev = event.ClientMessage(window=j, client_type=d.intern_atom("_NET_ACTIVE_WINDOW"),
                             data=(32, [2, X.CurrentTime, 0, 0, 0]))
    raiz.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
    d.flush()


def keep_on_top(widget):
    widget.raise_()
