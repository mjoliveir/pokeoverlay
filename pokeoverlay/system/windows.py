"""Windows: acha a janela do jogo, captura a imagem dela e lê texto com o OCR nativo do sistema."""
import ctypes, re, struct
from ctypes import wintypes as w

import numpy as np
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

u, g, k = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
u.GetDC.restype = g.CreateCompatibleDC.restype = w.HDC
u.GetDC.argtypes = [w.HWND]
u.ReleaseDC.argtypes = [w.HWND, w.HDC]
g.CreateCompatibleDC.argtypes = g.DeleteDC.argtypes = [w.HDC]
g.CreateCompatibleBitmap.restype = w.HBITMAP
g.CreateCompatibleBitmap.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int]
g.SelectObject.restype = w.HGDIOBJ
g.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
g.DeleteObject.argtypes = [w.HGDIOBJ]
g.GetDIBits.argtypes = [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT]
u.PrintWindow.argtypes = [w.HWND, w.HDC, w.UINT]
u.GetClientRect.argtypes = u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
u.ClientToScreen.argtypes = [w.HWND, ctypes.POINTER(w.POINT)]
u.GetForegroundWindow.restype = w.HWND
u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
u.IsIconic.argtypes = u.IsWindow.argtypes = u.IsWindowVisible.argtypes = [w.HWND]
k.OpenProcess.restype = w.HANDLE
k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
k.CloseHandle.argtypes = [w.HANDLE]
k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
ENUM = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
u.EnumWindows.argtypes = [ENUM, w.LPARAM]


def window_exe(hwnd):
    pid = w.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = k.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    buf, n = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
    ok = k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    k.CloseHandle(h)
    return buf.value if ok else ""


def find_game():
    """(hwnd, caminho do exe) do PokeMMO, ou (None, ''). Vai pelo executável: o título usa letras cirílicas."""
    found = []

    @ENUM
    def cb(h, _):
        r = w.RECT()
        if u.IsWindowVisible(h):
            exe = window_exe(h)
            if re.fullmatch(r"pokemmo(-debug)?\.exe", exe.rsplit("\\", 1)[-1].lower()):
                u.GetWindowRect(h, ctypes.byref(r))
                found.append(((r.right - r.left) * (r.bottom - r.top), h, exe))
        return True
    u.EnumWindows(cb, 0)
    return max(found)[1:] if found else (None, "")


def client_rect(hwnd):
    """(x, y, largura, altura) da área do jogo em pixels físicos, ou None se minimizado/fechado."""
    if not u.IsWindow(hwnd) or u.IsIconic(hwnd):
        return None
    r, p = w.RECT(), w.POINT(0, 0)
    u.GetClientRect(hwnd, ctypes.byref(r))
    u.ClientToScreen(hwnd, ctypes.byref(p))
    return (p.x, p.y, r.right, r.bottom) if r.right > 200 and r.bottom > 200 else None


def capture(hwnd):
    rect = client_rect(hwnd)
    if not rect:
        return None
    W, H = rect[2], rect[3]
    dc = u.GetDC(hwnd)
    mem = g.CreateCompatibleDC(dc)
    bmp = g.CreateCompatibleBitmap(dc, W, H)
    old = g.SelectObject(mem, bmp)
    try:
        if not u.PrintWindow(hwnd, mem, 3):      # PW_CLIENTONLY | PW_RENDERFULLCONTENT
            return None
        g.SelectObject(mem, old)
        head = ctypes.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, W, -H, 1, 32, 0, 0, 0, 0, 0, 0))
        buf = ctypes.create_string_buffer(W * H * 4)
        g.GetDIBits(mem, bmp, 0, H, buf, head, 0)
        return np.frombuffer(buf, np.uint8).reshape(H, W, 4)[:, :, 2::-1].copy()
    finally:
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(hwnd, dc)


def foreground():
    return u.GetForegroundWindow()


_engine = None


def ocr(img):
    """Texto das linhas de uma imagem em tons de cinza, pelo OCR nativo do Windows."""
    global _engine
    if _engine is None:
        _engine = OcrEngine.try_create_from_language(Language("en-US")) or OcrEngine.try_create_from_user_profile_languages()
        if _engine is None:
            raise RuntimeError("O Windows não tem nenhum idioma de OCR instalado")
    im = img.convert("RGBA")
    wr = DataWriter()
    wr.write_bytes(im.tobytes())
    bmp = SoftwareBitmap.create_copy_from_buffer(wr.detach_buffer(), BitmapPixelFormat.BGRA8, im.width, im.height)
    return [ln.text for ln in _engine.recognize_async(bmp).get().lines]


u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
u.GetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int]
u.SetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_ssize_t]
u.SetForegroundWindow.argtypes = [w.HWND]
u.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]


def accept_focus(widget, on):
    """Liga ou desliga WS_EX_NOACTIVATE, para clicar no painel não tirar o teclado do jogo."""
    h = int(widget.winId())
    ex = u.GetWindowLongPtrW(h, -20)
    u.SetWindowLongPtrW(h, -20, ex & ~0x08000000 if on else ex | 0x08000000)
    if on:
        u.SetForegroundWindow(h)


def give_focus(hwnd):
    u.SetForegroundWindow(hwnd)


def keep_on_top(widget):
    """Reafirma a posição acima do jogo sem ativar a janela."""
    u.SetWindowPos(int(widget.winId()), -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
