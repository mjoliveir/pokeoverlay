"""Tier competitivo (PvP do PokeMMO) de cada Pokémon."""
import pytest

from pokeoverlay.guia import Guia
from pokeoverlay.pokedb import PokeDB
from pokeoverlay.tier import ORDEM, Tiers


@pytest.fixture(scope="module")
def tiers():
    return Tiers()


@pytest.mark.parametrize("pid, tier, veredito", [
    (248, "OU", "Compensa muito"),      # Tyranitar
    (445, "OU", "Compensa muito"),      # Garchomp
    (68, "UU", "Compensa"),             # Machamp
    (254, "NU", "Compensa pouco"),      # Sceptile
    (263, "", "Não compensa"),          # Zigzagoon
    (264, "", "Não compensa"),          # Linoone
    (100, "NU", "Compensa pouco"),      # Voltorb, pelo Electrode
    (267, "", "Não compensa"),          # Beautifly
])
def test_tier(tiers, pid, tier, veredito):
    t = tiers.de(pid)
    assert (t["tier"], t["veredito"]) == (tier, veredito)


def test_conta_a_evolucao(tiers):
    assert tiers.de(129)["tier"] == "OU" and tiers.de(129)["det"] == "Virando Gyarados"
    assert tiers.de(253)["det"] == "Virando Sceptile"
    assert tiers.de(233)["det"] == "Virando Porygon-Z" and tiers.de(233)["mais"] == ["UU sem evoluir"]


def test_evolucao_com_varios_caminhos(tiers):
    e = tiers.de(133)
    assert e["tier"] == "UU" and e["det"] == "Virando Espeon ou Umbreon" and e["mais"] == ["NU virando Vaporeon ou Jolteon"]
    r = tiers.de(479)
    assert r["det"] == "Virando Rotom-Wash" and "NU sem evoluir" in r["mais"]


def test_lendario_sem_lista_nao_leva_veredito(tiers):
    assert tiers.de(150)["veredito"] == "Sem tier confirmado" and tiers.de(150)["cor"] == ""


def test_todos(tiers):
    for pid in range(1, 650):
        t = tiers.de(pid)
        assert t["tier"] in ORDEM and t["veredito"] and t["det"]
        assert "Aparece" not in t["det"]


def test_lista_de_cada_tier(tiers):
    by_id = PokeDB().by_id
    listas = {t: tiers.lista(t, by_id) for t in ORDEM[:-1]}
    nomes = {t: [n for _, n, _ in l] for t, l in listas.items()}
    assert all(l == sorted(l) and len(set(l)) == len(l) for l in nomes.values())
    assert sum(map(len, listas.values())) == len(tiers.tier) + sum(n.startswith("Rotom-") for _, n in tiers.vira["479"])
    assert "Garchomp" in nomes["OU"] and "Gible" not in nomes["OU"]        # só quem está no tier, não quem evolui para ele
    assert (479, "Rotom-Wash", ["Electric", "Water"]) in listas["OU"] and "Rotom" in nomes["NU"]


def test_blocos_da_lista():
    g = Guia(PokeDB())
    selos = lambda *a, **k: [b["tier"] for b in g.tier_list(*a, **k) if b["t"] == "selo"]
    assert selos("todos") == ["OU", "UU", "NU"] and selos("UU") == ["UU"]
    assert selos("todos", com_todos=False) == ["OU"]


def test_busca_mostra_o_tier():
    g = Guia(PokeDB())
    assert g.buscar("tyranitar", regiao="hoenn")[0]["det"] == "OU no PvP: compensa muito"
    assert g.buscar("zigzagoon")[0]["det"] == "Não compensa no PvP"
