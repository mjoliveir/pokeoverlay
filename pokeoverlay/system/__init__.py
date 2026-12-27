"""Camada do sistema: as mesmas funções em cada plataforma."""
import sys

if sys.platform == "win32":
    from .windows import accept_focus, capture, client_rect, find_game, foreground, give_focus, keep_on_top, ocr
elif hasattr(sys, "getandroidapilevel"):
    from .android import accept_focus, capture, client_rect, find_game, foreground, give_focus, keep_on_top, ocr
else:
    from .linux import accept_focus, capture, client_rect, find_game, foreground, give_focus, keep_on_top, ocr

__all__ = ["accept_focus", "capture", "client_rect", "find_game", "foreground", "give_focus", "keep_on_top", "ocr"]
