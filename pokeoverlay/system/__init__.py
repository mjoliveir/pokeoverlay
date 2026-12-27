"""Camada do sistema: find_game, client_rect, capture, foreground e ocr têm a mesma assinatura em cada plataforma."""
import sys

if sys.platform == "win32":
    from .windows import capture, client_rect, find_game, foreground, ocr
else:
    from .linux import capture, client_rect, find_game, foreground, ocr

__all__ = ["capture", "client_rect", "find_game", "foreground", "ocr"]
