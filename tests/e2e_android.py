"""Ponta a ponta no Android: lê telas simuladas com o ML Kit, liga o overlay de verdade, toca, digita e gira a tela.

Uso: python tests/e2e_android.py app-debug.apk   (com um emulador ou aparelho de teste no adb)
"""
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from celular import casos

PAC = "io.github.mjoliveir.pokeoverlay"
SAIDA = Path("telas-android")
falhas = []


def adb(*a, bruto=False, ok=True):
    r = subprocess.run(["adb", *a], capture_output=True, timeout=120)
    if ok and r.returncode:
        raise RuntimeError(f"adb {a}: {r.stderr.decode()}")
    return r.stdout if bruto else r.stdout.decode("utf8", "replace")


sh = lambda *a, **k: adb("shell", *a, **k)


def confere(nome, certo, detalhe=""):
    print("ok   " if certo else "FALHA", nome, detalhe, flush=True)
    if not certo:
        falhas.append(nome)


def foto(nome):
    SAIDA.mkdir(exist_ok=True)
    (SAIDA / f"{nome}.png").write_bytes(adb("exec-out", "screencap", "-p", bruto=True))


def espera(f, s=30):
    fim = time.time() + s
    while time.time() < fim:
        if r := f():
            return r
        time.sleep(.7)
    return None


def le(caminho):
    return sh(f"run-as {PAC} cat files/{caminho} 2>/dev/null", ok=False)


def janela(largura_min, largura_max):
    """Retângulo da janela visível do overlay com essa largura."""
    for bloco in re.split(r"\n\s*Window #\d+ ", sh("dumpsys", "window", "windows")):
        if "PokeOverlay" not in bloco.split("\n")[0] or not re.search(r"isVisible=true|isReadyForDisplay\(\)=true", bloco):
            continue
        m = re.search(r"\b(?:frame|mFrame)=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", bloco)
        if m:
            x0, y0, x1, y1 = map(int, m.groups())
            if largura_min <= x1 - x0 <= largura_max:
                return x0, y0, x1, y1


def toca(x, y):
    sh("input", "tap", str(int(x)), str(int(y)))


def main(apk):
    tudo = casos()
    print(adb("install", "-r", "-g", apk).strip())
    with tempfile.TemporaryDirectory() as t:
        pasta = Path(t) / "casos"
        pasta.mkdir()
        for n, (im, _, _) in tudo.items():
            im.save(pasta / f"{n}.png")
        sh("rm", "-rf", "/data/local/tmp/casos")
        adb("push", str(pasta), "/data/local/tmp/casos")
    sh("chmod", "-R", "a+rX", "/data/local/tmp/casos")

    sh("settings", "put", "global", "hide_error_dialogs", "1")      # travadas do próprio emulador cobrem a tela
    sh("settings", "put", "secure", "immersive_mode_confirmations", "confirmed")
    # 1. leitura com o ML Kit
    sh("am", "start", "-W", "-n", f"{PAC}/com.pokeoverlay.ProvaActivity", "--es", "casos", "/data/local/tmp/casos")
    r = {}

    def pronto():
        try:
            r.update(json.loads(le("prova.json") or "{}"))
        except ValueError:
            pass
        return "erro" in r or len(r) == len(tudo)
    espera(pronto, 900)         # o emulador do GitHub é bem mais lento que um celular
    print("lidos", len(r), "de", len(tudo), "ms por tela:", [x.get("ms") for x in r.values() if isinstance(x, dict)])
    if "erro" in r or not r:
        raise SystemExit(f"o núcleo não abriu: {r}\n{adb('logcat', '-d', '-t', '300')[-6000:]}")
    for n, (_, adv, meu) in tudo.items():
        x = r.get(n + ".png", {})
        confere(f"leitura {n}", (x.get("adv"), x.get("meu")) == (adv, meu), json.dumps(x, ensure_ascii=False)[:600])
        confere(f"local {n}", x.get("local") == "Route 110")

    # 2. o app ligado de verdade
    sh(f"run-as {PAC} touch files/PokeOverlay/depurar")
    sh("am", "force-stop", PAC)
    sh("appops", "set", PAC, "SYSTEM_ALERT_WINDOW", "allow")
    sh("appops", "set", PAC, "PROJECT_MEDIA", "allow")
    sh("am", "start", "-W", "-n", f"{PAC}/com.pokeoverlay.MainActivity")
    time.sleep(3)

    def acha(textos):
        return re.search(rf'text="(?:{textos})"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', sh("cat", "/sdcard/u.xml", ok=False))

    def fecha_avisos():
        """O emulador do GitHub é lento e o próprio sistema dele avisa que travou, por cima de tudo."""
        for _ in range(5):
            sh("uiautomator", "dump", "/sdcard/u.xml", ok=False)
            m = acha("Wait|Close app") if "isn't responding" in sh("cat", "/sdcard/u.xml", ok=False).replace("&apos;", "'") else None
            if not m:
                return
            x0, y0, x1, y1 = map(int, m.groups())
            toca((x0 + x1) / 2, (y0 + y1) / 2)
            time.sleep(1)

    def botao():
        fecha_avisos()
        return acha("Ligar o overlay|Jogar com o overlay")
    m = espera(botao, 60)
    foto("1_inicio")
    if not m:
        raise SystemExit("o botão inicial não apareceu")
    x0, y0, x1, y1 = map(int, m.groups())
    toca((x0 + x1) / 2, (y0 + y1) / 2)
    dens = int(re.search(r"(\d+)\s*$", sh("wm", "density").strip())[1]) / 160
    icone = lambda: janela(48 * dens, 56 * dens)
    painel = lambda: janela(240 * dens, 2000)
    achou = espera(icone, 40)
    confere("o ícone aparece", bool(achou), "" if achou else sh("dumpsys", "window", "windows")[:6000])

    for nome, caso in (("deitado", "fhd_deitado_16_simples"), ("em_pe", "em_pe_16_simples")):
        sh("am", "start", "-W", "-n", f"{PAC}/com.pokeoverlay.ProvaActivity", "--activity-clear-task",
           "--es", "mostrar", f"/data/local/tmp/casos/{caso}.png")
        time.sleep(6)
        fecha_avisos()
        foto(f"2_{nome}_icone")
        # Com o ícone fechado ele já lê a batalha; em pé, o painel aberto cobre o nome do meu Pokémon.
        fichas = lambda: "312.json" in le_pasta() and "253.json" in le_pasta()
        lidos = lambda: re.search(r"'id': 312.*'id': 253", (le("PokeOverlay/leituras.txt").strip().splitlines() or [""])[-1])
        confere(f"{nome}: leu a tela e baixou as fichas", bool(espera(lambda: lidos() and fichas(), 90)), le_pasta().replace("\n", " "))
        (SAIDA / f"quadro_{nome}.png").write_bytes(adb("exec-out", "run-as", PAC, "cat", "files/PokeOverlay/quadro.png", bruto=True))
        (SAIDA / f"leituras_{nome}.txt").write_text(le("PokeOverlay/leituras.txt"), "utf8")
        sh(f"run-as {PAC} rm files/PokeOverlay/leituras.txt", ok=False)
        i = icone()
        confere(f"{nome}: ícone na tela", bool(i), str(i))
        toca((i[0] + i[2]) / 2, (i[1] + i[3]) / 2)
        p = espera(painel, 15)
        confere(f"{nome}: painel abre", bool(p), str(p))
        time.sleep(3)
        foto(f"3_{nome}_resumo")
        # aba Golpes: segunda de cinco
        w = p[2] - p[0]
        toca(p[0] + w * .30, p[1] + dens * (24 + 48 + 6 + 20))
        time.sleep(1.5)
        foto(f"4_{nome}_golpes")
        # busca com o teclado
        toca(p[2] - dens * (8 + 44 + 6 + 22), p[1] + dens * 48)
        time.sleep(3)
        sh("input", "text", "gar")
        time.sleep(2)
        foto(f"5_{nome}_busca")
        q = painel()
        confere(f"{nome}: painel sobe com o teclado", bool(q) and q[1] <= p[1], str(q))
        sh("input", "keyevent", "66")
        time.sleep(2)
        confere(f"{nome}: busca abre a ficha", bool(espera(lambda: "282.json" in le_pasta(), 40)))
        time.sleep(1)
        foto(f"6_{nome}_consulta")
        # busca de golpe: a página abre sem internet
        toca(p[2] - dens * (8 + 44 + 6 + 22), p[1] + dens * 48)
        time.sleep(3)
        sh("input", "text", "flamethrower")
        time.sleep(2)
        sh("input", "keyevent", "66")
        time.sleep(2)
        foto(f"7_{nome}_golpe")
        confere(f"{nome}: painel volta ao lugar", painel() == p, f"{painel()} {p}")
        # arrastar pela faixa de cima e recolher
        sh("input", "swipe", *map(str, map(int, (p[0] + w / 2, p[1] + 12 * dens, p[0] + w / 2 + 60 * dens, p[1] + 52 * dens, 400))))
        time.sleep(1)
        q = painel()
        confere(f"{nome}: arrasta o painel", bool(q) and q[1] > p[1] and q[2] - q[0] == w, f"{p} -> {q}")
        toca(q[2] - dens * (8 + 22), q[1] + dens * 48)
        confere(f"{nome}: recolhe", bool(espera(icone, 8)) and not painel())
    # 3. desligar soltando o ícone no X
    i = icone()
    W, H = map(int, re.search(r"(\d+)x(\d+)\s*$", sh("wm", "size").strip()).groups())
    sh("input", "swipe", *map(str, map(int, ((i[0] + i[2]) / 2, (i[1] + i[3]) / 2, W / 2, H - dens * 66, 900))))
    sumiu = espera(lambda: not icone(), 10)
    if not sumiu:
        foto("8_x")
    confere("desliga no X", bool(sumiu), f"{i} -> {icone()}")
    log = adb("logcat", "-d")
    ruins = [ln for ln in log.splitlines() if re.search(r"FATAL EXCEPTION| E PokeOverlay|CONSOLE.*Uncaught|ANR in " + re.escape(PAC), ln)]
    confere("sem erros no registro", not ruins, "\n".join(ruins[:10]))
    if falhas:
        i = log.find("FATAL EXCEPTION")
        print(log[i:i + 4000] if i >= 0 else "")
        raise SystemExit(f"{len(falhas)} falhas: {falhas}")
    print("TUDO CERTO")


def le_pasta():
    return sh(f"run-as {PAC} ls files/PokeOverlay/pokemon 2>/dev/null", ok=False)


if __name__ == "__main__":
    main(sys.argv[1])
