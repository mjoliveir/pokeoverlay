"""O cérebro da versão Android, com um leitor de texto falso no lugar do ML Kit."""
import json

import numpy as np
import pytest

from celular import tela


class Ponte:
    linhas = []
    avisos = 0

    def ler(self, dados, largura, altura):
        assert len(dados) == largura * altura * 4
        return json.dumps(self.linhas)

    def mudou(self):
        self.avisos += 1


@pytest.fixture
def motor(tmp_path, monkeypatch):
    from pokeoverlay import movel, pokedb
    monkeypatch.setattr(movel, "CACHE", tmp_path)
    monkeypatch.setattr(pokedb, "CACHE", tmp_path)
    from pokeoverlay.system import android
    m = movel.Motor(Ponte())
    m._pedir = lambda pid: None
    m._sprite = lambda pid: ""
    yield m
    android.leitor = None


def lido(pid, nome, nivel, meu=False, x=0):
    return {"raw": nome, "id": pid, "level": nivel, "gender": "m", "mine": meu, "x": x, "y": 100, "scale": 1}


def batalha(m, adv, meus, t=0.0):
    m.reader.battle = lambda a, ler=None: (adv, meus)
    m.reader.battle_lines = lambda a, linhas: ([], [])
    m.imagem(np.zeros((720, 1600, 3), np.uint8), t)


def test_todas_as_telas_viram_json(motor):
    batalha(motor, [lido(29, "Nidoran", 3)], [lido(None, "Fofão", 44, True)])
    d = json.loads(motor.tela())
    assert [x["nome"] for x in d["topo"]] == ["Nidoran♀", "Fofão"] and d["abas"]
    for aba in d["abas"]:
        assert json.loads(motor.acao("aba", aba))["corpo"]
    assert "Fofão" in motor.acao("lutador", "meu:0")
    motor.acao("nomear", "Fofão")
    assert json.loads(motor.acao("termo", "gar"))["corpo"][1]["x"].startswith("Gar")
    motor.acao("abrir", "94")
    assert json.loads(motor.tela())["topo"][1]["nome"] == "Gengar"
    assert json.loads(motor.arq.read_text("utf8"))["apelidos"]


def test_aba_de_tiers(motor):
    d = json.loads(motor.acao("aba", "Tiers"))
    grade = lambda d: next(b["v"] for b in d["corpo"] if b["t"] == "grade")
    assert d["abas"] == ["Resumo", "Tiers"] and d["aba"] == "Tiers" and any(x[1] == "Garchomp" for x in grade(d))
    d = json.loads(motor.acao("tier", "UU"))
    pid, nome, tipos, img = grade(d)[0]
    d = json.loads(motor.acao("abrir", pid))
    assert d["topo"][0]["nome"] == nome and d["aba"] == "Resumo"
    d = json.loads(motor.acao("voltar", "1"))
    assert d["aba"] == "Tiers" and grade(d)[0][1] == nome
    batalha(motor, [lido(311, "Plusle", 13)], [lido(253, "Grovyle", 22, True)])
    d = json.loads(motor.tela())
    assert d["aba"] == "Resumo" and d["topo"][0]["on"]
    motor.acao("aba", "Tiers")
    assert json.loads(motor.acao("lutador", "meu:0"))["topo"][1]["on"]


def test_consulta_e_volta_na_batalha_nova(motor):
    motor.acao("busca", "1")
    motor.acao("abrir", "25")
    assert json.loads(motor.tela())["topo"][0]["titulo"] == "Consulta"
    batalha(motor, [lido(311, "Plusle", 13)], [lido(253, "Grovyle", 22, True)])
    d = json.loads(motor.tela())
    assert [x["titulo"] for x in d["topo"]] == ["Inimigo", "Seu"] and d["topo"][0]["on"]


def test_painel_nao_e_lido_como_jogo(motor):
    visto = []
    motor.imagem = lambda a: visto.append(a) or False
    lado, passo = 1600, 1600 * 4 + 64       # o Android costuma sobrar bytes no fim de cada linha
    dados = np.zeros((lado, passo), np.uint8)
    dados[440:1160] = 200                   # deitado: a tela fica no meio do quadrado
    motor.quadro(dados.tobytes(), passo, 1600, 720, 30, 200, 600, 700)
    a = visto[0]
    assert a.shape == (720, 1600, 3) and (a[200:700, 30:600] == 96).all()
    assert (a[:200] == 200).all() and (a[:, 600:] == 200).all()
    dados[:] = 0
    dados[:, 440 * 4:1160 * 4] = 200        # em pé
    motor.quadro(dados.tobytes(), passo, 720, 1600)
    assert visto[1].shape == (1600, 720, 3) and (visto[1] == 200).all()


def test_placas_lidas_juntas_e_so_quando_mudam(motor):
    from celular import casos
    im, adv, meu = casos()["fhd_deitado_16_simples"]
    a = np.asarray(im)
    vezes = []

    def ler(img):       # as duas placas empilhadas, cada uma com 84 px de altura e 12 de folga
        vezes.append(img.shape)
        return [("Minun Lv. 14", 88, 45, 300, 71), ("Grovyle Lv. 22 9", 88, 141, 330, 167)][:len(img) // 80]
    nomes = lambda r: [sorted(f"{motor.db.by_id[x['id']]['name']} {x['level']}{x['gender']}" for x in l) for l in r]
    motor.reader.read_plate = lambda *_: pytest.fail("não devia precisar do recorte")
    assert nomes(motor.reader.battle(a, ler)) == [adv, meu] and len(vezes) == 1
    assert nomes(motor.reader.battle(a, ler)) == [adv, meu] and len(vezes) == 1
    b = a.copy()
    b[205:215, 270:276] = 255                   # mudou um pedaço do nível do adversário: só ele é relido
    assert nomes(motor.reader.battle(b, ler))[1] == meu
    assert len(vezes) == 2 and vezes[1][0] < vezes[0][0] * .6


def test_tela_enorme_e_reduzida(motor):
    visto = []
    motor.imagem = lambda a: visto.append(a) or False
    motor.quadro(np.full((2400, 2400, 4), 9, np.uint8).tobytes(), 2400 * 4, 3200, 1440, 0, 0, 320, 144)   # já vem reduzida
    assert visto[0].shape == (1080, 2400, 3) and (visto[0][:108, :240] == 96).all() and visto[0][108, 240, 0] == 9
    motor.quadro(np.zeros((2560, 2560, 4), np.uint8).tobytes(), 2560 * 4, 1600, 2560)
    assert visto[1].shape == (1728, 1080, 3)


def test_busca_de_golpes_e_voltar(motor):
    batalha(motor, [lido(253, "Grovyle", 22)], [])
    motor.acao("busca", "1")
    d = json.loads(motor.acao("termo", "flamethr"))
    item = next(b for b in d["corpo"] if b["t"] == "item")
    assert item["x"] == "Flamethrower" and item["tipos"] == [["Fire", "Fogo", ""]]
    d = json.loads(motor.acao("abrir", item["v"]))
    assert [x["titulo"] for x in d["topo"]] == ["Inimigo", "Golpe"] and not d["buscando"] and d["abas"] == ["Resumo", "Tiers"]
    assert any(b.get("x", "").startswith("2× contra Grovyle") for b in d["corpo"])
    quem = next(b for b in d["corpo"] if b["t"] == "item")
    assert json.loads(motor.acao("abrir", quem["v"]))["topo"][1]["nome"] == quem["x"]
    d = json.loads(motor.acao("voltar", "1"))
    assert d["topo"][1]["nome"] == "Flamethrower" and d["volta"]
    d = json.loads(motor.acao("voltar", "1"))
    assert d["topo"][0]["on"] and d["abas"] and d["corpo"][0]["t"] != "voltar"
    assert json.loads(motor.acao("golpe", "ThunderPunch"))["topo"][1]["nome"] == "Thunder Punch"
    for f in ("golpe", "habilidade", "item", "local", "tipo", "natureza", "tudo"):
        motor.acao("busca", "1")
        d = json.loads(motor.acao("filtro", f))
        assert f == "tudo" or sum(b["t"] == "item" for b in d["corpo"]) > 15
    motor.acao("termo", "²")
    assert json.loads(motor.acao("abrir", "local:hoenn-route-110"))["corpo"]
