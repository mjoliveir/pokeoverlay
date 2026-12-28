"""Gera pokeoverlay/seed/tier.json com o tier competitivo (PvP) do PokeMMO.

Uso: python ferramentas/gerar_tier.py pokemon_species.csv      (a tabela da PokéAPI)

As listas abaixo partem da relação completa do fórum oficial de novembro de 2022
(forums.pokemmo.com, tópico 151407) com todas as mudanças mensais publicadas desde então.
Para atualizar: leia o tópico "Usage Movements" do mês em Competition Alley, mova os nomes,
troque MES e rode de novo. Quem não está em nenhuma lista não tem tier.
"""
import csv
import json
import sys
from pathlib import Path

MES = "dezembro de 2026"
OU = """amoonguss breloom bronzong chandelure chansey conkeldurr dragonite dugtrio excadrill ferrothorn gallade garchomp gengar
gliscor gyarados heatran hydreigon infernape jellicent kingdra lucario mamoswine metagross mienshao pelipper porygon-z reuniclus
rotom-wash sableye scizor serperior skarmory slowking staraptor starmie suicune terrakion tyranitar volcarona weavile weezing zapdos"""
UU = """ambipom bisharp blissey cloyster cofagrigus crawdaunt crobat darmanitan donphan druddigon durant empoleon entei espeon
feraligatr forretress froslass gastrodon gligar haxorus heracross hippowdon honchkrow krookodile machamp magnezone meloetta nidoking
nidoqueen ninetales ninjask politoed porygon2 quagsire raikou rhyperior rotom-heat salamence scolipede shaymin sigilyph slowbro
spiritomb tangrowth tentacruel togekiss toxicroak umbreon venusaur yanmega"""
NU = """absol aerodactyl alakazam alomomola altaria arcanine audino azumarill blastoise blaziken braviary bronzor charizard cinccino
clefable ditto drapion dusclops eelektross electrode escavalier flygon gardevoir gigalith golbat golduck golem golurk hariyama
hitmonchan hitmontop houndoom jolteon kabutops kingler lanturn lilligant ludicolo magmortar magneton mandibuzz mantine medicham
milotic miltank mismagius moltres pikachu piloswine poliwrath probopass qwilfish roserade rotom rotom-fan rotom-mow sceptile
scrafty scyther seismitoad sharpedo skuntank sneasel snorlax steelix stoutland swampert tangela torkoal torterra typhlosion
vanilluxe vaporeon venomoth wobbuffet xatu zoroark"""
ORDEM = ["OU", "UU", "NU"]


def main(tabela):
    linhas = [r for r in csv.DictReader(open(tabela, encoding="utf8")) if int(r["id"]) <= 649]
    num = {r["identifier"]: int(r["id"]) for r in linhas}
    tier = {}
    for t, nomes in zip(ORDEM, (OU, UU, NU)):
        for n in nomes.split():
            assert n not in tier, f"{n} está em dois tiers"
            assert n in num or n.startswith("rotom-"), f"nome desconhecido: {n}"
            tier[n] = t
    filhos = {}
    for r in linhas:
        if r["evolves_from_species_id"]:
            filhos.setdefault(int(r["evolves_from_species_id"]), []).append(r["identifier"])

    def adiante(pid):
        for f in filhos.get(pid, []):
            yield f
            yield from adiante(num[f])

    saida = {"mes": MES, "tier": {}, "vira": {}, "lendarios": []}
    for nome, pid in num.items():
        if nome in tier:
            saida["tier"][str(pid)] = tier[nome]
        seguintes = list(adiante(pid)) + ([n for n in tier if n.startswith("rotom-")] if nome == "rotom" else [])
        vira = sorted(([tier[f], "-".join(p.capitalize() if len(p) > 1 or nome == "rotom" else p.upper() for p in f.split("-"))]
                       for f in seguintes if f in tier), key=lambda x: ORDEM.index(x[0]))
        if vira:
            saida["vira"][str(pid)] = vira
    saida["lendarios"] = [int(r["id"]) for r in linhas if "1" in (r["is_legendary"], r["is_mythical"]) and r["identifier"] not in tier]
    destino = Path(__file__).parents[1] / "pokeoverlay" / "seed" / "tier.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, separators=(",", ":")), "utf8")
    print({t: sum(v == t for v in tier.values()) for t in ORDEM}, destino.stat().st_size, "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
