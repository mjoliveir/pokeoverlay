"""Leitura de batalhas reais.

As capturas são do projeto ShakeChecker (github.com/ghostpixxel/ShakeChecker). Não são redistribuídas aqui:
o teste baixa cada uma na primeira vez e guarda em tests/capturas, que fica fora do repositório.
"""
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from pokeoverlay.pokedb import PokeDB
from pokeoverlay.vision import Reader

PASTA = Path(__file__).parent / "capturas"
URL = "https://raw.githubusercontent.com/ghostpixxel/ShakeChecker/main/fixtures/%s.png"
CASOS = {
    "1920x1080_resolution": ("Tentacool 24m", "Smeargle 67f"),
    "1_HP_red_health_sleeping_cave": ("Ursaring 40f", "Smeargle 67f"),
    "5x_horde_sleep": ("Poliwhirl 30m,Poliwhirl 30m,Poliwhirl 32m,Poliwhirl 31f,Poliwhirl 30m", "Smeargle 67f"),
    "5x_horde_3remain_1topleft_2right_": ("Kingler 28m,Kingler 28f,Kingler 28m", "Haxorus 100m"),
    "batle_action_attack_chat_minimized_3": ("Kricketune 20m", "Roserade 36f"),
    "batle_minimized_chat": ("Pidgey 14m", "Feraligatr 57m"),
    "double_battle_no_status": ("Combee 16m,Cherubi 17m", "Rotom 20,Staravia 29f"),
    "double_battle_red_health_burn": ("Raichu 36f,Gyarados 36m", "Infernape 38f,Staraptor 37f"),
    "full_health_nidoran_female": ("Nidoran♀ 3f", "Staryu 4"),
    "full_health_nidoran_male": ("Nidoran♂ 5m", "Charmander 9m"),
    "full_health_paralyzed": ("Cascoon 11m", "Rotom 20"),
    "full_health_trainer_battle_poisoned": ("Pachirisu 12f", "Roserade 29f"),
    "horde_triple_wild_encounter": ("Chatot 23f,Chatot 22m,Chatot 22f", "Staraptor 36f"),
    "rain_wild_encounter_4": ("Meowth 14f", "Nidoking 34m"),
    "wild_encounter_alpha_houndoom": ("Houndoom 70f", "Smeargle 100f"),
    "overworld_city_biking": ("", ""),
    "overworld_wild_running": ("", ""),
    "login_screen": ("", ""),
}
LOCAIS = {"double_battle_no_status": {"sinnoh"}, "batle_minimized_chat": {"johto"},
          "full_health_no_status": {"sinnoh"}, "wild_encounter_alpha_noctowl": {"johto"}}


@pytest.fixture(scope="module")
def leitor():
    return Reader(PokeDB())


def imagem(nome):
    f = PASTA / f"{nome}.png"
    if not f.exists():
        PASTA.mkdir(exist_ok=True)
        for vez in range(6):        # o GitHub às vezes recusa por excesso de conexões
            try:
                with urllib.request.urlopen(URL % nome, timeout=60) as r:
                    dados = r.read()
                break
            except OSError:
                if vez == 5:
                    raise
                time.sleep(2 ** vez)
        f.write_bytes(dados)
    return np.asarray(Image.open(f).convert("RGB"))[38:]     # sem a barra de título


def noutra_thread(f, *a):       # o OCR do Windows não pode bloquear a thread principal, como no app
    with ThreadPoolExecutor(1) as ex:
        return ex.submit(f, *a).result()


@pytest.mark.parametrize("nome", CASOS)
def test_batalha(leitor, nome):
    lados = noutra_thread(leitor.battle, imagem(nome))
    como = lambda l: ",".join(f"{leitor.db.by_id[r['id']]['name'] if r['id'] else '?' + r['raw']} "
                              f"{r['level']}{r['gender']}" for r in l)
    assert tuple(map(como, lados)) == CASOS[nome]


@pytest.mark.parametrize("nome", LOCAIS)
def test_regiao(leitor, nome):
    assert noutra_thread(leitor.region, imagem(nome))[0] == LOCAIS[nome]


@pytest.mark.parametrize("rota", ["109", "110"])
def test_rota_no_hud_em_portugues(leitor, rota):
    faixa = np.asarray(Image.open(Path(__file__).parent / f"hud_rota{rota}.png").convert("RGB"))
    assert noutra_thread(leitor.region, faixa) == ({"hoenn"}, f"Route {rota}")


def test_canal_nao_vira_rota(leitor):
    assert leitor._place("Route ROTA 1") is None
    assert leitor._place("Route 10'9 ROT.A") is None
    assert leitor._place("Route 110 ROTA CH 1") == ({"hoenn"}, "Route 110")
