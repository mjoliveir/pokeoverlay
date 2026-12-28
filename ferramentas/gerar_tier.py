"""Gera pokeoverlay/seed/tier.json: quanto vale usar cada Pokémon na campanha de cada região.

Uso: python ferramentas/gerar_tier.py PASTA
PASTA tem os cinco guias "In-Game Tier" do Smogon (smogon.com/ingame/guides) em .html e pokemon_species.csv da PokeAPI.
Do guia só entram o tier e quando o Pokémon aparece; os comentários ficam no site.
Saída: {região: {número: [[tier, condição, quando], ...]}}, do melhor para o pior, e a lista de "lendarios".
"""
import csv
import html
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

PASTA = Path(sys.argv[1])
SAIDA = Path(__file__).parent.parent / "pokeoverlay/seed"
GUIAS = {"kanto": "adv_frlg_ingametiers", "johto": "hgss_ingame_tier", "hoenn": "adv_rse_ingametiers",
         "sinnoh": "dpp_plat_ingametiers", "unova": "bw_ingametiers"}
ORDEM = ["S", "A", "Alto", "B", "Médio", "C", "Baixo", "D", "Mínimo", "E", "-"]
NOME = {"High": "Alto", "Middle": "Médio", "Low": "Baixo", "Bottom": "Mínimo"}
QUANDO = [("beginning", "inicio"), ("start", "inicio"), ("very early", "inicio"), ("early", "cedo"), ("mid", "meio"),
          ("late", "tarde"), ("end", "fim"), ("post", "fim")]
CONDICAO = {"Trade": "com troca", "No Trade": "sem troca"}


def limpo(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def norm(s):
    s = s.lower().replace("♀", "f").replace("♂", "m").replace("é", "e")
    return re.sub(r"[^a-z0-9]", "", s)


especies = [e for e in csv.DictReader((PASTA / "pokemon_species.csv").open(encoding="utf8")) if int(e["id"]) <= 649]
por_nome = {norm(e["identifier"]): int(e["id"]) for e in especies}
pai = {int(e["id"]): int(e["evolves_from_species_id"] or 0) for e in especies}
nomes = {p["id"]: p["name"] for p in json.loads((SAIDA / "index.json").read_text("utf8"))}
filhos = defaultdict(list)
for i, p in pai.items():
    filhos[p].append(i)


def acima(i):
    while i := pai.get(i, 0):
        yield i


def abaixo(i, menos=()):
    for f in filhos[i]:
        if f not in menos:
            yield f
            yield from abaixo(f, menos)


def entradas(arq):
    tier = None
    for p in re.split(r"(?=<h[1-4][ >])", (PASTA / f"{arq}.html").read_text("utf8")):
        m = re.match(r"<(h[1-4])[^>]*>(.*?)</\1>(.*)", p, re.S)
        if not m:
            continue
        nome = limpo(m[2]).replace("\u0422", "T")          # o guia de Kanto tem um T do alfabeto russo nos títulos
        t = re.fullmatch(r"([SABCDE])-[Tt]ier|(High|Middle|Low|Bottom) Tier|(Untiered)", nome)
        if t:
            tier = t[1] or NOME.get(t[2]) or "-"
        elif m[1] == "h2":
            tier = None
        elif tier and m[1] in ("h3", "h4"):
            q = re.search(r"Availability:\s*(.{0,60})", limpo(m[3]))
            q = next((v for k, v in QUANDO if q and q[1].lower().startswith(k)), "")
            yield tier, nome, q


saida = {}
for regiao, arq in GUIAS.items():
    lidas = []
    for tier, nome, quando in entradas(arq):
        nome, _, obs = nome.partition(" (")
        obs = obs.rstrip(")")
        i, alvo = por_nome[norm(nome)], por_nome.get(norm(obs))
        cond = CONDICAO.get(obs, "")
        if "only" in obs.lower() and "emerald" not in obs.lower():
            cond = "lista de " + obs.lower().replace(" only", "").replace(" and ", " e ").replace("ruby", "Ruby").replace("sapphire", "Sapphire")
        elif obs and not alvo and not cond and "only" not in obs.lower():
            sys.exit(f"não entendi: {regiao} {nome} ({obs})")
        lidas.append((tier, alvo or i, cond, quando, bool(alvo)))
    donos = {i for _, i, *_ in lidas}
    r = defaultdict(list)
    for tier, i, cond, quando, ramo in lidas:
        linha = {i, *abaixo(i, donos)}
        for k in linha:
            r[k].append([tier, cond, quando])
        for k in acima(i):         # quem ainda vai evoluir: o tier é o da evolução citada
            if k not in donos or ramo or not any(k == x and not c for _, x, c, *_ in lidas):
                r[k].append([tier, ", ".join(x for x in (f"virando {nomes[i]}", cond) if x), quando])
    for k in r:
        if not filhos[k] and {"com troca", "sem troca"} <= {c for _, c, _ in r[k]}:
            r[k] = [[t, "", q] for t, c, q in r[k] if c == "com troca"]      # a forma final já passou pela troca
        r[k] = sorted((x for n, x in enumerate(r[k]) if x not in r[k][:n]), key=lambda x: ORDEM.index(x[0]))
    saida[regiao] = {str(k): r[k] for k in sorted(r)}
    print(regiao, len(lidas), "entradas,", len(r), "Pokémon")
saida["lendarios"] = [int(e["id"]) for e in especies if "1" in (e["is_legendary"], e["is_mythical"])]
(SAIDA / "tier.json").write_text(json.dumps(saida, ensure_ascii=False, separators=(",", ":")), "utf8")
