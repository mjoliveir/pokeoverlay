"""Tier de cada Pokémon na região que está sendo jogada."""
import pytest

from pokeoverlay.guia import Guia
from pokeoverlay.pokedb import PokeDB
from pokeoverlay.texto import REGIOES
from pokeoverlay.tier import QUANDO, VEREDITO, Tiers


@pytest.fixture(scope="module")
def tiers():
    return Tiers()


def test_toda_regiao_tem_lista_valida(tiers):
    assert set(tiers.dados) == set(REGIOES)
    for lista in tiers.dados.values():
        assert len(lista) > 150
        for pid, linhas in lista.items():
            assert 1 <= int(pid) <= 649 and linhas
            for t, _, quando in linhas:
                assert t in VEREDITO or t == "-"
                assert quando in QUANDO or not quando


def test_muda_com_a_regiao(tiers):
    machamp = {r: tiers.curto(68, r) for r in REGIOES}
    assert machamp == {"kanto": "C", "johto": "A", "hoenn": "Médio", "sinnoh": "Alto", "unova": ""}


def test_evolucao_herda_o_tier_da_linha(tiers):
    for pid in (252, 253, 254):
        t = tiers.de(pid, "hoenn")
        assert (t["tier"], t["veredito"], t["cor"]) == ("Alto", "Compensa", "bom")


def test_condicoes(tiers):
    assert tiers.de(133, "johto")["mais"] == ["B virando Vaporeon", "C virando Espeon, Flareon ou Jolteon", "E virando Umbreon"]
    assert tiers.de(67, "kanto")["mais"] == ["C com troca", "D sem troca"]
    assert tiers.de(68, "kanto")["mais"] == []          # o Machamp já veio da troca
    assert any("Lendário" in x for x in tiers.de(382, "hoenn")["mais"])


def test_sem_tier_diz_por_que(tiers):
    fora, depois = tiers.de(495, "hoenn"), tiers.de(374, "hoenn")
    assert fora["tier"] == depois["tier"] == "" and "Unova C" in fora["fora"]
    assert fora["det"] != depois["det"] and "Sem tier em Hoenn" == fora["veredito"]


def test_todo_pokemon_em_toda_regiao(tiers):
    for pid in range(1, 650):
        for r in REGIOES:
            t = tiers.de(pid, r)
            assert t["veredito"] and (t["det"] or t["tier"])


def test_busca_mostra_o_tier():
    g = Guia(PokeDB())
    assert g.buscar("grovyle", regiao="hoenn")[0]["det"] == "Tier Alto em Hoenn"
    assert g.buscar("snivy", regiao="hoenn")[0]["det"] == ""
