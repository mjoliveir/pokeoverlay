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
    m.reader.battle = lambda a: (adv, meus)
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
    w, h, passo = 1600, 720, 1600 * 4 + 64       # o Android costuma sobrar bytes no fim de cada linha
    dados = np.full((h, passo), 200, np.uint8)
    motor.quadro(dados.tobytes(), w, h, passo, 30, 200, 600, 700)
    a = visto[0]
    assert a.shape == (h, w, 3) and (a[200:700, 30:600] == 96).all()
    assert (a[:200] == 200).all() and (a[:, 600:] == 200).all()


def test_tela_enorme_e_reduzida(motor):
    visto = []
    motor.imagem = lambda a: visto.append(a) or False
    im = np.asarray(tela(3200, 1440, 2.6, 16, []).convert("RGBA"))
    motor.quadro(im.tobytes(), 3200, 1440, 3200 * 4)
    assert visto[0].shape == (1080, 2400, 3)
