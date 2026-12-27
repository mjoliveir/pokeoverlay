"""Busca geral: golpes, habilidades, itens, tipos, naturezas e locais."""
import pytest

from pokeoverlay.guia import FILTROS, Guia
from pokeoverlay.pokedb import PokeDB, parse_encontros


@pytest.fixture(scope="module")
def guia():
    return Guia(PokeDB())


def primeiro(guia, termo, **k):
    return guia.buscar(termo, regiao="hoenn", **k)[0]["v"]


@pytest.mark.parametrize("termo, chave", [
    ("flamethrower", "golpe:flamethrower"), ("Thunder Punch", "golpe:thunder-punch"), ("ThunderPunch", "golpe:thunder-punch"),
    ("sand-attack", "golpe:sand-attack"), ("Faint Attack", "golpe:feint-attack"), ("hi jump kick", "golpe:high-jump-kick"),
    ("tm35", "golpe:flamethrower"), ("intimidate", "habilidade:intimidate"), ("leftovers", "item:leftovers"),
    ("adamant", "natureza:adamant"), ("água", "tipo:Water"), ("agua", "tipo:Water"), ("water", "tipo:Water"),
    ("route 110", "local:hoenn-route-110"), ("rota 110", "local:hoenn-route-110"), ("route 1", "local:kanto-route-1"),
    ("94", "94"), ("gengar", "94"), ("nidoran♀", "29"), ("mr mime", "122"), ("farfetchd", "83")])
def test_acha(guia, termo, chave):
    assert primeiro(guia, termo) == chave


def test_filtros(guia):
    for f, _ in FILTROS[1:]:
        res = guia.buscar("", f, "hoenn")
        assert res and all((x["v"].partition(":")[0] if ":" in x["v"] else "pokemon") == f for x in res)
    assert guia.buscar("") == [] and guia.buscar("zzzz") == []
    assert guia.buscar("", "local", "hoenn")[0]["v"].startswith("local:hoenn-")


def test_filtro_errado_nao_esconde_o_resultado(guia):
    res = guia.buscar_ou_tudo("flamethrower", "habilidade")
    assert res[0]["x"].startswith("Nada em Habilidades") and res[1]["v"] == "golpe:flamethrower"
    assert guia.buscar_ou_tudo("zzzz", "habilidade") == []


def test_todas_as_paginas(guia):
    conhecidos = {"h", "p", "tipos", "linha", "botao", "opcoes", "item", "golpes", "espera"}
    for tipo, chave, *_ in guia.indice:
        if tipo == "pokemon":
            continue
        for tudo in (False, True):
            blocos = guia.pagina(chave, ("Grovyle", ["Grass"]), tudo=tudo)
            assert blocos and {b["t"] for b in blocos} <= conhecidos
            for b in blocos:
                if b["t"] == "item":
                    assert guia.nome(b["v"]) == b["x"]
        assert guia.nome(chave) and guia.rotulo(chave)


def test_golpe_com_valores_da_quinta_geracao(guia):
    txt = {b["n"]: b["x"] for b in guia.pagina("golpe:flamethrower") if b["t"] == "linha"}
    assert txt["Poder"] == "95" and txt["PP"] == "15"
    assert any(b.get("x") == "2× contra Grovyle, que está na batalha"
               for b in guia.pagina("golpe:flamethrower", ("Grovyle", ["Grass"])))
    assert guia.por["golpe"]["charm"]["tipo"] == "Normal"       # virou Fada só na 6ª geração


def test_encontros_so_do_jogo_da_regiao(guia):
    linha = lambda nome, jogos, nivel: (
        f'<tr><td><a class="ent-name" href="/pokedex/{nome}">x</a></td>' +
        "".join(f'<td class="cell-loc-game{"" if j[1] else " cell-loc-game-blank"}">{j[0]}</td>' for j in jogos) +
        f'<td><img title="Common"></td><td class="cell-num">{nivel}</td></tr>')
    html = ('<h2>Generation 3</h2><h3>Walking</h3><table class="data-table"><tbody>' +
            linha("electrike", [("R", 1), ("E", 1)], "12-13") + linha("electrike", [("E", 1)], "14") +
            linha("minun", [("R", 1), ("E", 0)], "12") + "</tbody></table>")
    assert parse_encontros(html, "hoenn", guia.db.by_slug) == [["", "Walking", 309, "12 a 14", "comum"]]
