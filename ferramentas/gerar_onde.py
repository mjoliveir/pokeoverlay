"""Gera pokeoverlay/seed/onde.json: o melhor lugar para capturar cada Pokémon em cada região do PokeMMO.

Uso: python ferramentas/gerar_onde.py monsters.json
monsters.json é a lista que o próprio cliente do PokeMMO exporta (cópia em github.com/Team-Porygon-PokeMMO/PokeMMO-Data).
Aqui ficam só região, lugar, jeito, níveis e chance. Quem só vem de evento, fóssil, presente ou troca não tem lugar.
"""
import collections
import json
import sys
from pathlib import Path

SAIDA = Path(__file__).parents[1] / "pokeoverlay" / "seed" / "onde.json"
JEITO = {"Grass": "na grama", "Dark Grass": "na grama escura", "Cave": "na caverna", "Water": "surfando", "Inside": "lá dentro",
         "Old Rod": "pescando com Old Rod", "Good Rod": "pescando com Good Rod", "Super Rod": "pescando com Super Rod",
         "Rocks": "quebrando pedras", "Headbutt": "com Headbutt nas árvores", "Honey Tree": "nas árvores com mel",
         "Shadow": "nas sombras que aparecem", "Dust Cloud": "nas nuvens de poeira", "Fishing": "nos pontos de pesca que aparecem",
         "Sweet Scent": "usando Sweet Scent"}
ESTACAO = {"Spring": "na primavera", "Summer": "no verão", "Autumn": "no outono", "Winter": "no inverno"}
HORA = (("rarity_morning", "de manhã"), ("rarity_day", "de dia"), ("rarity_night", "à noite"))


def chance(t):
    """Em %. Com Lure, encontros especiais e "???" o jogo não diz quanto: valem menos que qualquer chance conhecida."""
    sem_numero = {"--": 0, "Lure": .6, "Special": .4, "???": .2}
    return sem_numero[t] if t in sem_numero else float(t.rstrip("%"))


def melhor(locais):
    grupos = collections.defaultdict(list)
    for x in locais:
        grupos[x["location_name_full"], x["type"], x["is_horde_3x"] or x["is_horde_5x"], "Lure" in [x[h] for h, _ in HORA]].append(x)
    out = []
    for (lugar, tipo, horda, isca), v in grupos.items():
        maior = max(chance(x[h]) for x in v for h, _ in HORA)
        if not maior:
            continue
        horas = [n for h, n in HORA if any(chance(x[h]) for x in v)]
        quando = {x["season"] for x in v if any(chance(x[h]) for h, _ in HORA)}
        obs = []
        if horda and tipo != "Sweet Scent":
            obs.append("em horda")
        if isca:
            obs.append("com Lure ativo")
        if len(horas) < 3:
            obs.append("só " + " e ".join(horas))
        if "Any" not in quando and len(quando) < 4:
            obs.append("só " + " e ".join(ESTACAO[q] for q in ESTACAO if q in quando))
        nota = maior * (len(horas) / 3) ** .5 * (1 if "Any" in quando else len(quando) / 4) ** .5
        out.append((nota, [lugar, ", ".join([JEITO.get(tipo, tipo)] + obs), min(x["min_level"] for x in v), max(x["max_level"] for x in v),
                           f"{maior:g}%" if maior >= 1 else ""]))
    return max(out, key=lambda x: x[0])[1] if out else None


def main(arquivo):
    onde = {}
    for p in json.loads(Path(arquivo).read_text("utf8")):
        if p["id"] > 649:
            continue
        por = collections.defaultdict(list)
        for x in p["locations"]:
            por[x["region_name"].lower()].append(x)
        if achou := {r: m for r, v in sorted(por.items()) if (m := melhor(v))}:
            onde[p["id"]] = achou
    SAIDA.write_text(json.dumps(onde, ensure_ascii=False, separators=(",", ":")), "utf8")
    print(len(onde), "Pokémon,", SAIDA.stat().st_size, "bytes")
    return onde


if __name__ == "__main__":
    main(sys.argv[1])
