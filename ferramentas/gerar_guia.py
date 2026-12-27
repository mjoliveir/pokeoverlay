"""Gera pokeoverlay/seed/guia.json: golpes, habilidades, itens, naturezas e locais até a 5ª geração.

Uso: python ferramentas/gerar_guia.py PASTA
PASTA tem move_all.html, ability.html, item_all.html e location.html do Pokémon DB, e csv/ com as tabelas da PokeAPI.
Efeitos e nomes vêm do Pokémon DB; valores antigos e quem aprende em Black 2 e White 2 vêm da PokeAPI.
"""
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from bs4 import BeautifulSoup

PASTA = Path(sys.argv[1])
SAIDA = Path(__file__).parent.parent / "pokeoverlay/seed/guia.json"
B2W2, ULTIMO = 14, 649
TIPOS = ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel", "Fire", "Water", "Grass",
         "Electric", "Psychic", "Ice", "Dragon", "Dark"]
CLASSES = {"1": "status", "2": "physical", "3": "special"}


def tabela(nome):
    with open(PASTA / f"csv/{nome}.csv", encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def pagina(nome):
    return BeautifulSoup((PASTA / f"{nome}.html").read_text("utf8"), "lxml")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("é", "e"))


def texto(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()


ordem = {v["id"]: int(v["order"]) for v in tabela("version_groups")}


def golpes():
    site = {}
    for tr in pagina("move_all").select("tbody tr"):
        c = tr.find_all("td")
        a = c[0].a
        site[norm(a.get_text())] = {"nome": a.get_text(), "slug": a["href"].rsplit("/", 1)[1], "efeito": texto(c[6]),
                                    "chance": texto(c[7]).replace("—", "")}
    nomes = {n["move_id"]: n["name"] for n in tabela("move_names") if n["local_language_id"] == "9"}
    antes = defaultdict(list)       # valores que valiam antes de cada mudança posterior a Black 2 e White 2
    for m in tabela("move_changelog"):
        if ordem[m["changed_in_version_group_id"]] > ordem[str(B2W2)]:
            antes[m["move_id"]].append(m)
    itens = {i["id"]: i["identifier"] for i in tabela("items")}
    tm = {m["move_id"]: itens[m["item_id"]].upper() for m in tabela("machines") if m["version_group_id"] == str(B2W2)}
    quem = defaultdict(lambda: defaultdict(dict))
    grupo = {"1": "nivel", "2": "ovo", "3": "tutor", "4": "tm"}
    for r in tabela("pokemon_moves"):
        if r["version_group_id"] == str(B2W2) and int(r["pokemon_id"]) <= ULTIMO and r["pokemon_move_method_id"] in grupo:
            q = quem[r["move_id"]][grupo[r["pokemon_move_method_id"]]]
            pid, nv = int(r["pokemon_id"]), int(r["level"] or 0)
            q[pid] = min(nv, q.get(pid, 999))
    out, faltou = [], []
    for m in tabela("moves"):
        if int(m["generation_id"]) > 5 or int(m["id"]) > 10000:
            continue
        s = site.get(norm(nomes[m["id"]]))
        if not s:
            faltou.append(nomes[m["id"]])
            continue
        v = {k: m[k] for k in ("type_id", "power", "pp", "accuracy")}
        for mud in sorted(antes[m["id"]], key=lambda x: -ordem[x["changed_in_version_group_id"]]):
            v.update({k: mud[k] for k in v if mud[k]})
        t = int(v["type_id"])
        out.append({**s, "tipo": TIPOS[t - 1] if t <= 17 else "Normal", "cat": CLASSES[m["damage_class_id"]],
                    "poder": int(v["power"] or 0), "prec": int(v["accuracy"] or 0), "pp": int(v["pp"] or 0),
                    "prio": int(m["priority"]), "tm": tm.get(m["id"], ""),
                    "quem": {g: sorted(([p, n] if g == "nivel" else p) for p, n in d.items())
                             for g, d in quem[m["id"]].items()}})
    print("golpes", len(out), "sem página:", faltou)
    return sorted(out, key=lambda x: x["nome"])


def habilidades():
    ids = {a["id"]: norm(a["identifier"]) for a in tabela("abilities")
           if int(a["generation_id"]) <= 5 and a["is_main_series"] == "1"}
    slots = {(int(r["pokemon_id"]), r["slot"]): r["ability_id"] for r in tabela("pokemon_abilities")}
    for r in sorted(tabela("pokemon_abilities_past"), key=lambda r: -int(r["generation_id"])):
        if int(r["generation_id"]) >= 5:
            slots[int(r["pokemon_id"]), r["slot"]] = r["ability_id"]
    quem = defaultdict(list)
    for (pid, slot), a in slots.items():
        if pid <= ULTIMO and a in ids:
            quem[ids[a]].append((pid, int(slot == "3")))
    out = []
    for tr in pagina("ability").select("tbody tr"):
        c = tr.find_all("td")
        n = norm(c[0].get_text())
        if n in ids.values():
            q = {}
            for pid, oculta in sorted(quem[n]):
                q.setdefault(pid, oculta)
            out.append({"nome": texto(c[0]), "slug": c[0].a["href"].rsplit("/", 1)[1], "efeito": texto(c[2]),
                        "quem": [[p, o] for p, o in q.items()]})
    print("habilidades", len(out), "de", len(ids))
    return out


def itens():
    antigos = {r["item_id"] for r in tabela("item_game_indices") if int(r["generation_id"]) <= 5}
    ids = {norm(r["name"]): r["item_id"] for r in tabela("item_names")
           if r["local_language_id"] == "9" and r["item_id"] in antigos}
    grupo = {v["id"]: v["version_group_id"] for v in tabela("versions")}
    geracao = {v["id"]: int(v["generation_id"]) for v in tabela("version_groups")}
    leva = defaultdict(dict)
    for r in tabela("pokemon_items"):
        pid = int(r["pokemon_id"])
        if pid <= ULTIMO and geracao[grupo[r["version_id"]]] <= 5:
            leva[r["item_id"]][pid] = max(int(r["rarity"]), leva[r["item_id"]].get(pid, 0))
    out = {}
    for tr in pagina("item_all").select("tbody tr"):
        c = tr.find_all("td")
        nome, cat = texto(c[0].a or c[0]), texto(c[1])
        i = ids.get(norm(nome))
        if i and cat != "Machines" and nome not in out:
            out[nome] = {"nome": nome, "slug": norm(nome), "cat": cat, "efeito": texto(c[2]),
                         "quem": sorted(([p, r] for p, r in leva[i].items()), key=lambda x: (-x[1], x[0]))}
    print("itens", len(out))
    return list(out.values())


def locais():
    out, vistos = [], set()
    for a in pagina("location").select('a[href^="/location/"]'):
        slug = a["href"].rsplit("/", 1)[1]
        reg = slug.split("-")[0]
        if reg in ("kanto", "johto", "hoenn", "sinnoh", "unova") and slug not in vistos:
            vistos.add(slug)
            out.append({"nome": texto(a), "slug": slug, "regiao": reg})
    print("locais", len(out))
    return out


naturezas = [{"nome": n["identifier"].capitalize(), "slug": n["identifier"], "sobe": int(n["increased_stat_id"]) - 1,
              "desce": int(n["decreased_stat_id"]) - 1} for n in tabela("natures")]
guia = {"golpe": golpes(), "habilidade": habilidades(), "item": itens(), "natureza": naturezas, "local": locais()}
SAIDA.write_text(json.dumps(guia, ensure_ascii=False, separators=(",", ":")), "utf8")
print(SAIDA.stat().st_size)
