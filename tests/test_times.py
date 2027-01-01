"""O motor das abas Meta e Time: notas dos movesets e dos times."""
import json
import random
import statistics
import sys
import time
from pathlib import Path

import pytest

from pokeoverlay.times import LETRAS, TAMANHO, Motor, letra
from pokeoverlay.ui.competitivo import calcular

RAIZ = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def m():
    return Motor()


def nota(m, chaves, tier="OU"):
    return m.nota_time(m.ajustar([str(c) for c in chaves], tier), tier)


def nomes(m, t):
    return {m.nome(m.sets[i]["k"]) for i in t}


def test_tabela_completa(m):
    assert m.duelos.shape == (len(m.sets), len(m.alvos))
    golpes = {g["nome"] for g in json.loads((RAIZ / "pokeoverlay/seed/guia.json").read_text("utf8"))["golpe"]}
    for s in m.sets:
        assert 1 <= s["nota"] <= 99 and s["i"] and 1 <= len(s["g"]) <= 4, s
        for ops in s["g"]:
            for g in ops:
                assert g in golpes or g.startswith("Hidden Power "), (m.nome(s["k"]), g)
    faltam = [p for p in range(1, 650) if not m.movesets(p)]
    assert faltam == [129, 201, 235, 360]       # Magikarp e Wynaut contam pela evolução; Unown e Smeargle ficam sem nota
    assert nomes(m, m.ajustar(["129"], "OU")) == {"Gyarados"}


def test_notas_separam_os_tiers(m):
    media = {t: statistics.mean(m.nota[i[0]] for k, i in m.linhas.items() if m.quem[k][3] == t) for t in ("OU", "UU", "NU", "")}
    assert media["OU"] > media["UU"] + 8 > media["NU"] + 16 > media[""] + 24
    assert letra(m.melhor_nota(445)) == "S" and letra(m.melhor_nota(130)) == "S"        # Garchomp e Gyarados
    assert letra(m.melhor_nota(263)) == "F" and letra(m.melhor_nota(267)) == "F"        # Zigzagoon e Beautifly
    assert [m.nota[i] for i in m.movesets(445)] == sorted((m.nota[i] for i in m.movesets(445)), reverse=True)


def test_letras():
    assert [letra(n) for n in (99, 88, 87, 74, 0)] == ["S", "S", "A", "B", "F"]
    assert [x for _, x in LETRAS] == list("SABCDEF")


def test_times_do_forum_ganham_dos_sorteados(m):
    sys.path.insert(0, str(RAIZ / "ferramentas"))
    num = {p["name"]: str(p["id"]) for p in json.loads((RAIZ / "pokeoverlay/seed/index.json").read_text("utf8"))}
    d = json.loads((RAIZ / "ferramentas/movesets_forum.json").read_text("utf8"))
    forum = [nota(m, [s["nome"] if s["nome"] in m.quem else num.get(s["nome"]) or "479" for s in t["time"]]) for t in d["times"]]
    assert statistics.median(forum) >= 88 and min(forum) >= 65
    random.seed(3)
    de = lambda t: [k for k in m.linhas if m.quem[k][3] == t]
    for tier, teto in (("UU", 74), ("NU", 60), ("", 45)):
        assert statistics.median(nota(m, random.sample(de(tier), 6)) for _ in range(60)) <= teto


def test_recomenda_mantendo_os_escolhidos(m):
    for meus in (["130"], ["130", "253"], ["130", "253", "267", "263", "133"], []):
        times = m.recomendar(meus, "OU")
        assert times and [t["nota"] for t in times] == sorted((t["nota"] for t in times), reverse=True)
        for t in times:
            quem = [m.sets[i]["k"] for i in t["time"]]
            assert len(quem) == TAMANHO == len({m.quem[k][0] for k in quem})
            assert all(k in quem or any(str(f) in quem for f in m.vira(int(k))) for k in meus), (meus, quem)
            assert t["nota"] == m.nota_time(t["time"], "OU") == nota(m, quem)       # a nota mostrada é a de quando se usa o time
    assert m.recomendar(["130", "212", "445", "113", "145", "448"], "OU") == []


def test_tirar_e_colocar_muda_os_times(m):
    a = calcular(m, ["130", "267"], "OU")
    b = calcular(m, ["130", "212"], "OU")
    assert b["nota"] > a["nota"]
    assert a["grupos"][0]["times"][0]["time"] != b["grupos"][0]["times"][0]["time"]


def test_trocas_sempre_melhoram(m):
    meus = ["130", "253", "267", "263", "133", "25"]
    r = calcular(m, meus, "OU")
    notas = [r["nota"]] + [t[2] for t in r["trocas"]]
    assert len(notas) == 4 and all(x < y for x, y in zip(notas, notas[1:]))
    for _, entra, n, onde, _ in r["trocas"]:       # fazer a troca dá mesmo a nota prometida
        meus[onde] = m.sets[entra]["k"]
        assert nota(m, meus) == n


def test_regras_dos_tiers(m):
    for tier, proibidos in (("UU", {"OU"}), ("NU", {"OU", "UU"})):
        for t in m.recomendar([], tier):
            assert not {m.quem[m.sets[i]["k"]][3] for i in t["time"]} & (proibidos | {"?"})
    assert not m.entra("130", "UU") and m.entra("254", "OU") and not m.entra("150", "OU")      # Mewtwo fica fora


def test_proibido_no_tier_nao_e_recomendado(m):
    meus = ["253", "263", "109"]                # Koffing vira Weezing, que é do OU
    r = calcular(m, meus, "NU")
    for g in r["grupos"]:
        for t in g["times"]:
            assert all(m.entra(m.sets[i]["k"], "NU") for i in t["time"]), nomes(m, t["time"])
            assert "Sceptile" in nomes(m, t["time"])
    assert r["grupos"][0]["titulo"] == "Times com os seus que entram no NU"
    sai, entra, _, onde, _ = r["trocas"][0]
    assert onde == 2 and m.nome(m.sets[sai]["k"]) == "Weezing" and m.entra(m.sets[entra]["k"], "NU")
    cheio = calcular(m, ["130", "212", "445", "113", "145", "448"], "UU")
    assert cheio["grupos"] and all(m.entra(m.sets[t[1]]["k"], "UU") for t in cheio["trocas"])
    assert calcular(m, ["130"], "NU")["trocas"]


def test_so_das_regioes_marcadas(m):
    for r in ("kanto", "johto", "hoenn", "sinnoh", "unova"):
        for tier in ("OU", "UU", "NU"):
            times = m.recomendar(["253"], tier, 2, [r])
            assert times, (r, tier)
            for t in times:
                assert "Sceptile" in nomes(m, t["time"])        # o do jogador fica, venha de onde vier
                for i in t["novos"]:
                    c = m.captura(int(m.num[i]), [r])
                    assert c and c[1] == r, (r, m.nome(m.sets[i]["k"]))
    r = calcular(m, ["130", "253", "263", "109", "133", "267"], "OU", ("hoenn",))
    assert r["trocas"] and all(m.captura(int(m.num[t[1]]), ["hoenn"]) for t in r["trocas"])


def test_onde_capturar(m):
    assert m.captura(376)[0] == 374                         # Metagross vem de Beldum
    assert m.captura(445, ["hoenn"]) is None and m.captura(445, ["hoenn", "sinnoh"])[1] == "sinnoh"     # Garchomp
    assert m.captura(145) is None                           # Zapdos não aparece na natureza
    assert m.captura(130, ["hoenn", "kanto"])[1] == "hoenn"     # a primeira região da lista tem preferência
    for p, regioes in m.onde.items():
        for r, (lugar, jeito, de, ate, chance) in regioes.items():
            assert r in ("kanto", "johto", "hoenn", "sinnoh", "unova") and lugar and jeito and 1 <= de <= ate <= 100, (p, r)
            assert not chance or 0 < float(chance.rstrip("%")) <= 100


def test_quem_compete_sem_evoluir(m):
    assert {m.sets[i]["k"] for i in m.opcoes("113", "OU")} == {"113", "242"}        # Chansey e Blissey
    assert {m.sets[i]["k"] for i in m.opcoes("233", "UU")} == {"233"}               # Porygon2: Porygon-Z é do OU
    assert {m.sets[i]["k"] for i in m.opcoes("253", "OU")} == {"254"}               # Grovyle só vale como Sceptile


def test_rotom_pode_usar_as_formas(m):
    assert "Rotom-Wash" in {m.sets[i]["k"] for i in m.opcoes("479", "OU")}
    assert nomes(m, m.ajustar(["Rotom-Wash"], "OU")) == {"Rotom-Wash"}


def test_analise(m):
    a = m.analise(m.ajustar(["130", "6", "18"], "OU"), "OU")       # três voadores
    assert "Electric" in dict(a["fracos"]) or "Rock" in dict(a["fracos"])
    assert "quem use Stealth Rock" in a["falta"] and a["cobre"] + len(a["perde"]) == a["total"] == 42


def test_rapido(m):
    t0 = time.perf_counter()
    calcular(m, ["130", "253"], "OU")
    assert time.perf_counter() - t0 < 6         # uns 0,6 s no meu computador; folga para máquinas lentas


def test_contas_de_dano():
    sys.path.insert(0, str(RAIZ / "ferramentas"))
    from simulador import Lutador, dano, duelo
    chomp = Lutador(445, "Garchomp", ("Dragon", "Ground"), [108, 130, 95, 80, 85, 102], 950, "Choice Band", "Rough Skin", "Adamant",
                    "252 Atk / 4 SpD / 252 Spe", ["Earthquake"])
    assert (chomp.hp, chomp.v[1], chomp.v[5]) == (183, 300, 154)        # 200 de Ataque, vezes 1,5 da Choice Band
    heatran = Lutador(485, "Heatran", ("Fire", "Steel"), [91, 90, 106, 130, 106, 77], 4300, "Leftovers", "Flash Fire", "Calm",
                      "252 HP / 4 Def / 252 SpD", ["Lava Plume"])
    assert dano(chomp, chomp.ataques[0], heatran) > 1.5                 # 4x fraco a Terra
    zapdos = Lutador(145, "Zapdos", ("Electric", "Flying"), [90, 90, 85, 125, 90, 100], 526, "Leftovers", "Pressure", "Timid",
                     "252 HP / 236 Def / 20 Spe", ["Hidden Power Ice"])
    assert dano(chomp, chomp.ataques[0], zapdos) == 0                   # imune
    assert duelo(zapdos, chomp)[0] > .8 and duelo(chomp, zapdos)[0] < .2


def test_explica_todo_time(m):
    """Os textos citam só quem está no time e batem com os números do motor."""
    for meus, tier in ((["130", "253", "263", "109"], "OU"), ([], "UU"), (["253"], "NU"), (["129"], "OU"), (["132", "202", "479"], "OU")):
        r = calcular(m, meus, tier)
        for t in [x for g in r["grupos"] for x in g["times"]]:
            e = t["explica"]
            assert [q for q, _ in e["plano"]][:2] == ["Ideia", "Começo"] and e["plano"][-1][0] == "Fim"
            assert [i for i, _ in e["cada"]] == t["time"] and all(len(p) > 30 for _, p in e["cada"])
            assert f"para {m.analise(t['time'], tier)['cobre']} dos" in e["vantagem"]
            textos = [x for _, x in e["plano"]] + [p for _, p in e["cada"]] + [e["vantagem"], e["cuidado"]]
            assert not [x for x in textos if "None" in x or "  " in x or ".." in x or " ." in x], textos
            comeca = e["plano"][1][1].removeprefix("Comece com ")
            assert any(comeca.startswith(n) for n in nomes(m, t["time"]))
        assert all(len(t) == 5 and t[4] for t in r["trocas"])


def test_explica_qualquer_moveset(m):
    from pokeoverlay.explica import Explicador
    x = Explicador(m, "OU")
    for i in range(len(m.sets)):
        e = x.time([i], [i])
        assert e["cada"][0][1][0].isupper() and "None" not in str(e), e


def test_explica_o_que_o_novo_acrescenta(m):
    r = calcular(m, ["130", "109"], "OU")
    t = r["grupos"][0]["times"][0]
    novos = {i: p for i, p in t["explica"]["cada"] if i in t["novos"]}
    assert sum("os seus não seguram" in p for p in novos.values()) >= 3
    assert "o seu de hoje, para" in t["explica"]["vantagem"]
