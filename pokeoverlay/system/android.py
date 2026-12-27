"""Android: o app em Kotlin captura a tela e mostra o painel; aqui só chega o leitor de texto dele (ML Kit)."""
import json

import numpy as np

leitor = None       # objeto Kotlin com ler(bytes RGBA, largura, altura) -> JSON


def linhas(img):
    """[(texto, x0, y0, x1, y1)] de uma imagem PIL ou matriz RGB."""
    a = np.asarray(img)
    if a.ndim == 2:
        a = np.repeat(a[:, :, None], 3, 2)
    rgba = np.full((*a.shape[:2], 4), 255, np.uint8)
    rgba[:, :, :3] = a
    return [tuple(x) for x in json.loads(str(leitor.ler(rgba.tobytes(), a.shape[1], a.shape[0])))]


def ocr(img):
    return [x[0] for x in sorted(linhas(img), key=lambda x: (x[2] // 12, x[1]))]


def _nada(*_):
    return None


accept_focus = capture = client_rect = find_game = foreground = give_focus = keep_on_top = _nada
