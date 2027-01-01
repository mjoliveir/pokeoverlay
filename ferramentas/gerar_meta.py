"""Gera pokeoverlay/seed/meta.json e duelos.bin: os movesets de cada Pokémon, a nota deles e quem ganha de quem.

    python ferramentas/gerar_meta.py pokemon_species.csv pokemon.csv      (as duas tabelas são do PokeAPI)

Os movesets vêm de movesets_forum.json, copiados do fórum oficial do PokeMMO: os times de exemplo de OU (tópicos 191536 e
152068) e os compêndios de OU, UU e NU (162835, 162873 e 163400). Quem não aparece lá ganha movesets calculados com os golpes
que aprende em Black 2 e White 2.
"""
import collections
import csv
import difflib
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from simulador import (CHART, CURA, GOLPES, GUIA, NATUREZAS, SEED, SOBE, TIPO_DO_ITEM, Lutador, _base, dano, duelo, eficacia, lim)  # noqa: E402

AQUI = Path(__file__).parent
TIERS = ["OU", "UU", "NU"]
ROTOM = {"Rotom-Heat": "Fire", "Rotom-Wash": "Water", "Rotom-Frost": "Ice", "Rotom-Fan": "Flying", "Rotom-Mow": "Grass"}
ITENS = {"nevermeltice": "Never-Melt Ice", "chopleberry": "Chople Berry", "chopleberryy": "Chople Berry", "choppleberry": "Chople Berry",
         "blackglasses": "Black Glasses"}
# Ponto de partida da nota: o tier, que é o que os jogadores provaram na prática. "?" são os lendários fora das listas.
PRIORI = {"OU": 65, "UU": 54, "NU": 41, "": 9, "?": 50}
# Não dá para simular: um copia o adversário e o outro só devolve dano. Ficam no meio da tabela, com o moveset de sempre.
FIXOS = {"132": {"item": ["Choice Scarf"], "hab": "Imposter", "nat": ["Relaxed"], "evs": "252 HP", "golpes": [["Transform"]], "uso": 0, "f": 1},
         "202": {"item": ["Leftovers"], "hab": "Shadow Tag", "nat": ["Bold"], "evs": "252 HP / 252 Def / 4 SpD",
                 "golpes": [["Counter"], ["Mirror Coat"], ["Encore"], ["Destiny Bond"]], "uso": 0, "f": 0}}

INDICE = json.loads((SEED / "index.json").read_text("utf8"))
TIER = json.loads((SEED / "tier.json").read_text("utf8"))
NUM = {lim(p[c]): p["id"] for p in INDICE for c in ("slug", "name")} | {"gastrodoneast": 423}
POR = {p["id"]: p for p in INDICE}


def opcoes(t):
    return [x.strip() for x in re.split(r"\s*/\s*", t) if x.strip()]


def golpe(t):
    """"Hidden Power Grass / Electric" -> ["Hidden Power Grass", "Hidden Power Electric"]"""
    out = []
    for x in opcoes(re.sub(r"[\[\]()]", "", t)):
        x = re.sub(r"Fight$", "Fighting", x)
        if x in CHART and out and out[-1].startswith("Hidden Power"):
            x = "Hidden Power " + x
        if not x.startswith("Hidden Power"):
            n = lim(x)
            perto = [n] if n in GOLPES else difflib.get_close_matches(n, GOLPES, 1, .8)        # há erros de digitação no fórum
            if not perto:
                print("golpe desconhecido:", x)
                continue
            if perto[0] != n:
                print("golpe corrigido:", x, "->", GOLPES[perto[0]]["nome"])
            x = GOLPES[perto[0]]["nome"]
        out.append(x)
    return out


def normal(s, uso):
    itens = [ITENS.get(lim(i), i) for i in opcoes(s["item"])]
    nat = [n for n in re.split(r"\s*(?:/|\bor\b|,)\s*", s.get("nat", "")) if n in NATUREZAS]
    hab = opcoes(s.get("hab", ""))
    evs = re.split(r"\s+or\s+", s.get("evs", ""))[0].strip()
    return {"item": itens, "hab": hab[0] if hab else "", "nat": nat, "evs": evs, "golpes": [x for g in s["golpes"][:4] if (x := golpe(g))],
            "uso": uso, "f": 1}


def parecidos(a, b):
    """Mesmo moveset com um golpe trocado e um item da mesma família."""
    fam = lambda i: i if i.startswith("Choice") or i in ("Assault Vest", "Life Orb") else "outro"
    ga, gb = {g[0] for g in a["golpes"]}, {g[0] for g in b["golpes"]}
    todos = {x for g in b["golpes"] for x in g}
    return len(ga & gb) >= 3 and fam(a["item"][0]) == fam(b["item"][0]) or a["item"][0] in b["item"] and len(ga & todos) >= 4


def do_forum():
    d = json.loads((AQUI / "movesets_forum.json").read_text("utf8"))
    quem = collections.defaultdict(list)
    usos = collections.Counter()
    for t in d["times"]:
        peso = 2 if t["topico"] == 191536 else 1        # este tópico é de 2025 e 2026; o outro é de 2022
        for s in t["time"]:
            k = chave(s["nome"])
            usos[k] += peso
            quem[k].append(normal(s, peso))
    for tier, lista in d["compendios"].items():
        for s in lista:
            quem[chave(s["nome"])].append(normal(s, 0))
    for k, sets in quem.items():
        juntos = []
        for s in sorted(sets, key=lambda s: -s["uso"]):
            if len(s["golpes"]) < 4 and k != "132":
                continue
            igual = next((x for x in juntos if parecidos(s, x)), None)
            if not igual:
                juntos.append(s)
            else:
                igual["uso"] += s["uso"]
                for campo in ("nat", "evs", "hab"):
                    igual[campo] = igual[campo] or s[campo]
        quem[k] = sorted(juntos, key=lambda s: -s["uso"])[:6]
    return quem, usos


def chave(nome):
    return nome if nome in ROTOM else str(NUM[lim(nome)])


def ficha(k):
    p = POR[479 if k in ROTOM else int(k)]
    if k in ROTOM:
        return 479, k, ["Electric", ROTOM[k]], [50, 65, 107, 105, 107, 86]
    return p["id"], p["name"], p["types"], p["stats"]


def lutador(k, s, pesos):
    pid, nome, tipos, base = ficha(k)
    return Lutador(pid, nome, tipos, base, pesos[pid], s["item"][0] if s["item"] else "", s["hab"],
                   s["nat"][0] if s["nat"] else "Hardy", s["evs"], [g[0] for g in s["golpes"]])


def papeis(k, s):
    """O que o moveset faz pelo time, em letras (ver pokeoverlay/times.py)."""
    n = {lim(re.sub("^Hidden Power.*", "Hidden Power", x)) for g in s["golpes"] for x in g[:1]}
    alt = {lim(x) for g in s["golpes"] for x in g}
    l = s["_l"]
    ev = lambda t: int((re.search(rf"(\d+) {t}", s["evs"]) or [0, 0])[1])
    out = ""
    out += "r" if "stealthrock" in n else ""
    out += "k" if n & {"spikes", "toxicspikes"} else ""
    out += "l" if n & {"rapidspin", "defog"} or l.hab == "Magic Bounce" else ""
    out += "v" if n & {"uturn", "voltswitch", "batonpass"} else ""
    out += "p" if any(a[5] > 0 and a[3] >= 40 for a in l.ataques) else ""
    out += "x" if l.v[5] >= 150 else ""
    out += "u" if n & set(SOBE) else ""
    out += "c" if n & CURA else ""
    out += "w" if n & {"wish", "healbell", "aromatherapy", "healingwish"} else ""
    out += "s" if alt & {"toxic", "willowisp", "thunderwave", "spore", "sleeppowder", "leechseed", "yawn", "stunspore"} else ""
    fis, esp = l.hp * l.v[2], l.hp * l.v[4]
    gordo = ev("HP") >= 120 or s["item"] and s["item"][0] in ("Eviolite", "Assault Vest")
    out += "D" if gordo and fis >= 22500 else ""
    out += "E" if gordo and esp >= 22500 else ""
    f = max([a[3] for a in l.ataques if a[2] == "physical"] or [0]) * l.v[1]
    e = max([a[3] for a in l.ataques if a[2] == "special"] or [0]) * l.v[3]
    out += "F" if f > e and f >= 15500 else ""
    out += "M" if e > f and e >= 15500 else ""
    return out


def estilo(s):
    nomes, item = [lim(g[0]) for g in s["golpes"]], s["item"][0] if s["item"] else ""
    prepara = next((g[0] for g in s["golpes"] if lim(g[0]) in SOBE), None)
    if item == "Choice Scarf":
        return "Velocidade com Choice Scarf"
    if item in ("Choice Band", "Choice Specs"):
        return f"Força com {item}"
    if prepara:
        return f"{prepara} e ataque"
    gordo = int((re.search(r"(\d+) HP", s["evs"]) or [0, 0])[1]) >= 120
    if set(nomes) & {"stealthrock", "spikes", "toxicspikes"}:
        return "Armadilhas" + (" e defesa" if gordo else " e ataque")
    return "Defensivo" if gordo else f"Ataque com {item}" if item else "Ataque"


# ------------------------------------------------------------ movesets calculados
def aprende(antes):
    de = collections.defaultdict(set)
    for g in GUIA["golpe"]:
        for lista in g["quem"].values():
            for q in lista:
                de[q[0] if isinstance(q, list) else q].add(g["nome"])
    out = {}
    for p in POR:
        t, x = set(de[p]), p
        while antes.get(x):
            x = antes[x]
            t |= de[x]
        out[p] = t
    return out


def calculados(pid, sabe, alvos, peso, vai_evoluir):
    """Monta alguns estilos de moveset com o que ele aprende e devolve os melhores."""
    p = POR[pid]
    b, tipos = p["stats"], tuple(p["types"])
    habs = [a["nome"] for a in GUIA["habilidade"] for q, oculta in a["quem"] if q == pid and not oculta] or [""]
    nomes = sorted(sabe)
    atk = [g for g in nomes if (x := _base(g)) and (x[3] >= 40 or x[0] in ("lowkick", "grassknot", "seismictoss", "nightshade"))]
    fis, esp = b[1], b[3]
    lados = [0] if fis > esp * 1.15 else [1] if esp > fis * 1.15 else [0, 1]
    out = []

    def quatro(l, quantos, item, hab):
        """Os golpes que, juntos, mais machucam os alvos: cada novo só vale pelo que acrescenta."""
        cat = ("physical", "special")[l]
        cand = []
        for g in atk:
            x = _base(g)
            if x[2] != cat and x[0] not in ("seismictoss", "nightshade"):
                continue
            t = Lutador(pid, "", tipos, b, peso[pid], item, hab, ("Adamant", "Modest")[l], ("252 Atk / 252 Spe", "252 SpA / 252 Spe")[l], [g])
            cand.append((g, [min(1, dano(t, t.ataques[0], a) * w0) for a, w0 in alvos] if t.ataques else [0]))
        esc, tem = [], [0] * len(alvos)
        while cand and len(esc) < quantos:
            g, d = max(cand, key=lambda c: (sum(max(x, y) for x, y in zip(c[1], tem)), c[0]))
            esc.append(g)
            tem = [max(x, y) for x, y in zip(d, tem)]
            cand = [c for c in cand if c[0] != g]
        return esc

    def poe(item, hab, nat, evs, golpes):
        if 1 <= len(golpes) <= 4:
            out.append({"item": [item], "hab": hab, "nat": [nat], "evs": evs, "golpes": [[g] for g in golpes], "uso": 0, "f": 0})

    for hab in habs:
        for l in lados:
            rapido = b[5] >= 65
            nat = (("Jolly" if rapido else "Adamant"), ("Timid" if rapido else "Modest"))[l]
            ev = ("252 Atk / 4 SpD / 252 Spe", "252 SpA / 4 SpD / 252 Spe")[l] if b[5] >= 45 else ("252 HP / 252 Atk / 4 SpD", "252 HP / 252 SpA / 4 SpD")[l]
            quatros = quatro(l, 4, "Life Orb", hab)
            for item in ("Life Orb", ("Choice Band", "Choice Specs")[l], "Choice Scarf"):
                poe(item, hab, nat, ev, quatros)
            uteis = [g for g in nomes if lim(g) in SOBE and (1, 3)[l] in SOBE[lim(g)] and lim(g) not in ("honeclaws", "meditate", "sharpen", "howl", "bellydrum")]
            if uteis:
                g = max(uteis, key=lambda g: (sum(SOBE[lim(g)].values()), g))
                poe("Life Orb", hab, nat, ev, [g] + quatro(l, 3, "Life Orb", hab))
        tem = {lim(g): g for g in nomes}
        cura = next((tem[c] for c in ("recover", "roost", "softboiled", "slackoff", "milkdrink", "synthesis", "moonlight", "morningsun",
                                      "healorder", "rest") if c in tem), None)
        ajuda = [tem[c] for c in ("stealthrock", "spikes", "rapidspin", "defog", "spore", "willowisp", "toxic", "leechseed", "thunderwave") if c in tem]
        l = 0 if fis >= esp else 1
        base = quatro(l, 2, "Leftovers", hab)
        for evs, nat in (("252 HP / 252 Def / 4 SpD", ("Impish", "Bold")[l]), ("252 HP / 4 Def / 252 SpD", ("Careful", "Calm")[l])):
            poe("Eviolite" if vai_evoluir else "Leftovers", hab, nat, evs, (base[:2 if cura else 2] + ajuda[:1 if cura else 2] + ([cura] if cura else []))[:4])
    return out


def trabalho(args):
    """Notas de alguns Pokémon contra todos os alvos dos três tiers."""
    quem, alvos, pesos, sabe, evolui = args
    alvos = [(t, k, lutador(k, s, pesos), w) for t, k, s, w in alvos]
    ou = [(l, 1) for t, _, l, _ in sorted(alvos, key=lambda a: -a[3]) if t == "OU"][:16]       # os que mais aparecem
    out = []
    for k, sets in quem:
        pid = ficha(k)[0]
        if not sets:
            # Escolhe os três melhores estilos contra os alvos principais; só eles enfrentam a lista inteira.
            notas = []
            for s in calculados(pid, sabe[pid], ou, pesos, evolui[pid]):
                l = lutador(k, s, pesos)
                notas.append((sum(sum(duelo(l, a)) for a, _ in ou), s))
            vistos, sets = set(), []
            for _, s in sorted(notas, key=lambda x: -x[0]):
                if estilo(s) not in vistos and len(sets) < 3:
                    vistos.add(estilo(s))
                    sets.append(s)
        feitos = []
        for s in sets:
            l = lutador(k, s, pesos)
            linha = []
            for _, _, a, _ in alvos:
                v1, v2 = duelo(l, a) if k not in FIXOS and a.pid not in (132, 202) else (.5, .45)
                linha.append(round(255 * (.5 * v1 + .5 * v2)))
            forca = sum(v * w for v, (t, _, _, w) in zip(linha, alvos) if t == "OU") / sum(w for t, _, _, w in alvos if t == "OU") / 255
            feitos.append((forca, s, linha))
        out.append((k, feitos))
    return out


def duelar(especies, tabela):
    linhas = [r for r in csv.DictReader(open(especies, encoding="utf8")) if int(r["id"]) <= 649]
    antes = {int(r["id"]): int(r["evolves_from_species_id"] or 0) for r in linhas}
    pesos = {int(r["id"]): int(r["weight"]) for r in csv.DictReader(open(tabela, encoding="utf8")) if int(r["id"]) <= 649}
    filhos = collections.defaultdict(list)
    for p, a in antes.items():
        if a and a <= 649:
            filhos[a].append(p)
    finais = lambda p: [f for x in filhos[p] for f in finais(x)] if filhos[p] else [p]
    evolui = {p: bool(filhos[p]) for p in POR}
    sabe = aprende(antes)
    forum, usos = do_forum()
    tier = {k: t for k, t in TIER["tier"].items()} | {n: t for t, n in TIER["vira"].get("479", []) if n in ROTOM}

    # Alvos: todo mundo de cada tier com o moveset mais comum dele, valendo mais quem aparece mais nos times.
    for k, s in FIXOS.items():
        forum[k] = forum.get(k) or [s]
    faltam = [k for k in tier if not forum.get(k)]
    base = [(t, k, forum[k][0], 1) for k, t in tier.items() if t == "OU" and forum.get(k)]
    for k, feitos in trabalho(([(k, []) for k in faltam], base, pesos, sabe, evolui)):
        forum[k] = [f[1] for f in feitos]
    assert not (sem := [k for k in tier if not forum[k]]), sem
    alvos = sorted(((t, k, forum[k][0], round(1 + usos[k] ** .75, 2) if t == "OU" else 1) for k, t in tier.items()),
                   key=lambda a: (TIERS.index(a[0]), -a[3], a[1]))

    chaves = [str(p) for p in POR if p not in (201, 235)] + list(ROTOM)       # Unown e Smeargle não têm moveset de PvP
    tarefas = [([(k, forum.get(k, [])) for k in chaves[i::24]], alvos, pesos, sabe, evolui) for i in range(24)]
    with ProcessPoolExecutor(6) as ex:
        prontos = dict(x for r in ex.map(trabalho, tarefas) for x in r)
    return prontos, alvos, chaves, tier, usos, pesos, {str(p): finais(p) for p in POR if filhos[p]}


def montar(prontos, alvos, chaves, tier, usos, pesos, finais):
    saida, matriz = [], bytearray()
    forcas = sorted(f for v in prontos.values() for f, s, _ in v)
    lugar = lambda f: sum(x <= f for x in forcas) / len(forcas)
    for k in chaves:
        pid = ficha(k)[0]
        t = tier.get(k, "?" if pid in TIER["lendarios"] else "")
        sets = []
        maior = max([s["uso"] for _, s, _ in prontos[k]] + [1])
        for i, (forca, s, linha) in enumerate(prontos[k]):
            s["_l"] = lutador(k, s, pesos)
            p = papeis(k, s)
            nota = (PRIORI[t] + min(12, 2.9 * usos[k] ** .5)                            # quanto o Pokémon aparece nos times
                    + (7 * s["uso"] / maior if usos[k] else 5 if i == 0 else 0)         # e quanto aparece este moveset dele
                    + (24 if t else 46) * (lugar(forca) - .5)                           # como ele se sai nos duelos contra o OU
                    + min(4, sum(c in "rklvwp" for c in p)))                            # e o que faz pelo resto do time
            sets.append((max(1, min(99, nota)), s, linha, p))
        for nota, s, linha, p in sorted(sets, key=lambda x: -x[0]):
            saida.append({"k": k, "e": estilo(s), "i": s["item"], "h": s["hab"], "n": s["nat"], "v": s["evs"], "g": s["golpes"],
                          "nota": round(nota), "uso": s["uso"], "f": s["f"], "p": p})
            matriz += bytes(linha)
    meta = {"mes": TIER["mes"], "times": sum(1 for _ in json.loads((AQUI / "movesets_forum.json").read_text("utf8"))["times"]),
            "quem": {k: [ficha(k)[0], ficha(k)[1], ficha(k)[2], tier.get(k, "?" if ficha(k)[0] in TIER["lendarios"] else "")] for k in chaves}, "sets": saida,
            "alvos": [[t, k, w] for t, k, _, w in alvos], "finais": finais}
    (SEED / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), "utf8")
    (SEED / "duelos.bin").write_bytes(matriz)
    print(len(saida), "movesets,", len(alvos), "alvos,", (SEED / "meta.json").stat().st_size, "+", len(matriz), "bytes")


if __name__ == "__main__":
    montar(*duelar(*sys.argv[1:3]))
