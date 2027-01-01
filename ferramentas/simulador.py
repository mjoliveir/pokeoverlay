"""Duelo um contra um no nível 50, com as contas de dano da 5ª geração. Serve para dar nota aos movesets (ver gerar_meta.py).

É uma aproximação: usa dano médio, não simula trocas, acertos críticos nem efeitos raros.
"""
import json
import math
import re
import sys
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).parents[1]
sys.path.insert(0, str(RAIZ))
from pokeoverlay.pokedb import CHART, SEED, TYPES  # noqa: E402

lim = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
GUIA = json.loads((SEED / "guia.json").read_text("utf8"))
GOLPES = {lim(g["nome"]): g for g in GUIA["golpe"]}
NATUREZAS = {n["nome"]: (n["sobe"], n["desce"]) for n in GUIA["natureza"]}
EVS = {"hp": 0, "atk": 1, "def": 2, "spa": 3, "spd": 4, "spe": 5}

VARIOS = {"iciclespear", "bulletseed", "rockblast", "tailslap", "pinmissile", "bonerush", "armthrust", "cometpunch", "furyattack",
          "furyswipes", "spikecannon", "barrage", "doubleslap"}
DOIS = {"doublehit", "dualchop", "bonemerang", "doublekick", "geargrind", "twineedle"}
SOCOS = {"machpunch", "icepunch", "thunderpunch", "firepunch", "drainpunch", "bulletpunch", "meteormash", "hammerarm", "skyuppercut",
         "shadowpunch", "dynamicpunch", "megapunch", "dizzypunch", "cometpunch", "focuspunch"}
RECUO = {"bravebird", "flareblitz", "doubleedge", "woodhammer", "headsmash", "volttackle", "wildcharge", "takedown", "submission",
         "headcharge", "jumpkick", "highjumpkick"}
LENTOS = {"solarbeam", "hyperbeam", "gigaimpact", "blastburn", "hydrocannon", "frenzyplant", "rockwrecker", "roaroftime", "skyattack",
          "razorwind", "skullbash", "fly", "dig", "dive", "bounce", "shadowforce", "freezeshock", "iceburn", "skydrop"}
CAI = {"overheat", "dracometeor", "leafstorm", "psychoboost"}          # perdem força a cada uso
FORA = {"explosion", "selfdestruct", "focuspunch", "dreameater", "snore", "lastresort", "counter", "mirrorcoat", "metalburst", "bide",
        "futuresight", "doomdesire", "fling", "naturalgift", "spitup", "beatup", "endeavor", "finalgambit", "fakeout", "synchronoise",
        "fissure", "horndrill", "guillotine", "sheercold", "present", "magnitude", "trumpcard", "wringout", "crushgrip", "flail",
        "reversal", "rollout", "iceball", "uproar", "belch", "falseswipe"}
PODER = {"return": 102, "frustration": 102, "gyroball": 75, "electroball": 75, "facade": 70, "acrobatics": 55, "eruption": 105,
         "waterspout": 105, "storedpower": 30, "punishment": 60, "triplekick": 47, "tripleaxel": 90, "hex": 50, "venoshock": 65}
SOBE = {"swordsdance": {1: 2}, "dragondance": {1: 1, 5: 1}, "nastyplot": {3: 2}, "calmmind": {3: 1, 4: 1}, "bulkup": {1: 1, 2: 1},
        "quiverdance": {3: 1, 4: 1, 5: 1}, "shellsmash": {1: 2, 3: 2, 5: 2, 2: -1, 4: -1}, "agility": {5: 2}, "rockpolish": {5: 2},
        "tailglow": {3: 3}, "growth": {1: 1, 3: 1}, "workup": {1: 1, 3: 1}, "curse": {1: 1, 2: 1, 5: -1}, "coil": {1: 1, 2: 1},
        "honeclaws": {1: 1}, "shiftgear": {1: 1, 5: 2}, "bellydrum": {1: 6}, "howl": {1: 1}, "meditate": {1: 1}, "sharpen": {1: 1}}
CURA = {"roost", "recover", "softboiled", "slackoff", "synthesis", "moonlight", "morningsun", "milkdrink", "wish", "healorder", "rest"}
TIPO_DO_ITEM = {"Mystic Water": "Water", "Charcoal": "Fire", "Miracle Seed": "Grass", "Magnet": "Electric", "Silk Scarf": "Normal",
                "Black Glasses": "Dark", "Never-Melt Ice": "Ice", "Black Belt": "Fighting", "Poison Barb": "Poison", "Soft Sand": "Ground",
                "Sharp Beak": "Flying", "Twisted Spoon": "Psychic", "Silver Powder": "Bug", "Hard Stone": "Rock", "Spell Tag": "Ghost",
                "Dragon Fang": "Dragon", "Metal Coat": "Steel", "Light Ball": ""}
IMUNE = {"Levitate": {"Ground"}, "Flash Fire": {"Fire"}, "Water Absorb": {"Water"}, "Volt Absorb": {"Electric"}, "Sap Sipper": {"Grass"},
         "Storm Drain": {"Water"}, "Lightning Rod": {"Electric"}, "Lightningrod": {"Electric"}, "Motor Drive": {"Electric"},
         "Dry Skin": {"Water"}}


class Lutador:
    """Um Pokémon com um moveset. `golpes` já vem com uma escolha por espaço."""

    def __init__(self, pid, nome, tipos, base, peso, item, hab, nat, evs, golpes):
        self.pid, self.nome, self.tipos, self.peso = pid, nome, tuple(tipos), peso
        self.item, self.hab = item, hab
        sobe, desce = NATUREZAS.get(nat, (1, 1))
        ev = dict.fromkeys(range(6), 0)
        for n, s in re.findall(r"(\d+)\s*(HP|Atk|Def|SpA|SpD|Spe)", evs):
            ev[EVS[s.lower()]] = int(n)
        v = [int((2 * base[i] + 31 + ev[i] // 4) * 50 / 100) + (60 if i == 0 else 5) for i in range(6)]
        for i in range(1, 6):
            if sobe != desce:
                v[i] = int(v[i] * (1.1 if i == sobe else .9 if i == desce else 1))
        if pid == 292:
            v[0] = 1
        self.hp = v[0]
        if hab in ("Huge Power", "Pure Power"):
            v[1] *= 2
        if hab == "Hustle":
            v[1] *= 1.5
        if hab == "Guts" and item in ("Flame Orb", "Toxic Orb"):
            v[1] *= 1.5
        if hab == "Fur Coat":
            v[2] *= 2
        if item == "Choice Band":
            v[1] *= 1.5
        if item == "Choice Specs":
            v[3] *= 1.5
        if item == "Light Ball":
            v[1], v[3] = v[1] * 2, v[3] * 2
        if item == "Eviolite":
            v[2], v[4] = v[2] * 1.5, v[4] * 1.5
        if item == "Assault Vest":
            v[4] *= 1.5
        if item == "Choice Scarf":
            v[5] *= 1.5
        if (hab, item) == ("Speed Boost", item):
            v[5] *= 1.5
        self.v = v
        self.nomes = [lim(re.sub(r"^Hidden Power.*", "Hidden Power", g)) for g in golpes]
        self.ataques = [a for g in golpes if (a := ataque(g, self))]
        sobem = [SOBE[n] for n in self.nomes if n in SOBE]
        self.sobe = sobem[0] if sobem and not item.startswith("Choice") and item != "Assault Vest" else None
        self.cura = .5 if set(self.nomes) & (CURA - {"rest", "wish"}) else .25 if set(self.nomes) & {"rest", "wish"} else 0
        self.resto = (1 / 8 if hab == "Poison Heal" and item == "Toxic Orb" else 1 / 16 if item == "Leftovers" or item == "Black Sludge" and
                      "Poison" in self.tipos else -1 / 10 if item == "Life Orb" and hab not in ("Magic Guard", "Sheer Force") else 0)


@lru_cache(None)
def _base(g):
    hp = re.match(r"Hidden Power\s*\(?\[?(\w+)", g)
    n = "hiddenpower" if g.startswith("Hidden Power") else lim(g)
    m = GOLPES.get(n)
    if not m or m["cat"] == "status" or n in FORA:
        return None
    if n in ("seismictoss", "nightshade"):
        return n, m["tipo"], m["cat"], 50, 1, 0
    pod = 70 if n == "hiddenpower" else PODER.get(n, m["poder"] or 0)
    tipo = hp[1] if hp and hp[1] in TYPES else m["tipo"]
    if n not in ("lowkick", "grassknot") and pod < 15:
        return None
    return n, tipo, m["cat"], pod, (m["prec"] or 100) / 100, m["prio"]


def ataque(g, dono):
    b = _base(g)
    if not b:
        return None
    n, tipo, cat, pod, prec, prio = b
    if n in VARIOS:
        pod *= 5 if dono.hab == "Skill Link" else 4 if dono.item == "Loaded Dice" else 3
    elif n in DOIS:
        pod *= 2
    if n in LENTOS and not (n == "solarbeam" and dono.hab == "Drought"):
        pod *= .5
    if n == "weatherball":
        tipo, pod = ("Fire", 100) if dono.hab in ("Chlorophyll", "Drought") else ("Water", 100) if dono.hab in ("Swift Swim", "Drizzle") \
            else (tipo, pod)
    if n == "facade" and dono.item in ("Flame Orb", "Toxic Orb"):
        pod = 140
    if n == "acrobatics" and dono.item in ("", "Flying Gem"):
        pod = 110
    if n in CAI:
        pod *= 1.15 if dono.hab == "Contrary" else .8
    if n in ("hurricane", "thunder") and dono.hab in ("Drizzle", "Swift Swim"):
        prec = 1
    if dono.hab == "No Guard":
        prec = 1
    if dono.hab == "Hustle" and cat == "physical":
        prec *= .8
    if dono.hab == "Technician" and pod <= 60:
        pod *= 1.5
    if dono.hab == "Iron Fist" and n in SOCOS:
        pod *= 1.2
    if dono.hab == "Reckless" and n in RECUO:
        pod *= 1.2
    if dono.hab == "Sheer Force" and GOLPES[n]["chance"] and n not in CAI | {"closecombat", "superpower", "hammerarm"}:
        pod *= 1.3
    if dono.hab == "Drizzle" or dono.hab == "Swift Swim":
        pod *= 1.5 if tipo == "Water" else .5 if tipo == "Fire" else 1
    if dono.hab == "Drought" or dono.hab == "Chlorophyll":
        pod *= 1.5 if tipo == "Fire" else .5 if tipo == "Water" else 1
    if tipo in dono.tipos and n not in ("seismictoss", "nightshade"):
        pod *= 2 if dono.hab == "Adaptability" else 1.5
    if TIPO_DO_ITEM.get(dono.item) == tipo:
        pod *= 1.2
    if dono.item == f"{tipo} Gem":
        pod *= 1.25          # vale uma vez só
    if dono.item == "Life Orb":
        pod *= 1.3
    return n, tipo, cat, pod, prec, prio


@lru_cache(None)
def eficacia(tipo, defensores):
    m = 1.0
    for d in defensores:
        m *= CHART[tipo].get(d, 1)
    return m


def dano(a, g, b, sa=None, sb=None):
    """Fração do HP de `b` que o golpe tira em média. `sa` e `sb` são os aumentos de status de cada um."""
    n, tipo, cat, pod, prec, prio = g
    m = eficacia(tipo, b.tipos)
    fura = a.hab in ("Mold Breaker", "Teravolt", "Turboblaze")
    if not fura and tipo in IMUNE.get(b.hab, ()) or b.item == "Air Balloon" and tipo == "Ground":
        return 0
    if b.hab == "Wonder Guard" and m <= 1 and not fura:
        return 0
    if not m and not (a.hab == "Scrappy" and tipo in ("Normal", "Fighting")):
        return 0
    m = m or 1
    if n in ("seismictoss", "nightshade"):
        return 50 / b.hp
    if n in ("lowkick", "grassknot"):
        kg = b.peso / 10
        pod = (20 if kg < 10 else 40 if kg < 25 else 60 if kg < 50 else 80 if kg < 100 else 100 if kg < 200 else 120) * (
            (1.5 if tipo in a.tipos else 1) * (1.3 if a.item == "Life Orb" else 1))
    if n == "gyroball":
        pod *= min(150, 25 * b.v[5] / max(1, a.v[5])) / 75
    fis = cat == "physical"
    at = b.v[1] if n == "foulplay" else a.v[1 if fis else 3]
    df = b.v[2 if fis or n in ("psyshock", "psystrike", "secretsword") else 4]
    up = lambda s, i: 1 if not s or not s.get(i) else (2 + s[i]) / 2 if s[i] > 0 else 2 / (2 - s[i])
    if b.hab != "Unaware":
        at *= up(sa, 1 if fis else 3)
    if a.hab != "Unaware":
        df *= up(sb, 2 if fis else 4)
    if b.hab == "Intimidate" and fis and a.hab not in ("Clear Body", "Hyper Cutter", "White Smoke", "Defiant", "Contrary"):
        at *= .8
    d = (22 * pod * at / df / 50 + 2) * .925 * m
    if m > 1:
        d *= (.75 if b.hab in ("Filter", "Solid Rock") and not fura else 1) * (1.2 if a.item == "Expert Belt" else 1)
    elif m < 1 and a.hab == "Tinted Lens":
        d *= 2
    if b.hab == "Thick Fat" and tipo in ("Fire", "Ice") and not fura or b.hab == "Heatproof" and tipo == "Fire":
        d *= .5
    if b.hab == "Dry Skin" and tipo == "Fire":
        d *= 1.25
    if b.hab == "Multiscale" and not fura:
        d *= .75             # só vale com o HP cheio
    return d * prec / b.hp


def _melhor(a, b, sa=None, sb=None):
    """(dano por turno, dano do melhor golpe de prioridade)"""
    x = y = 0
    for g in a.ataques:
        d = dano(a, g, b, sa, sb)
        x = max(x, d)
        if g[5] > 0:
            y = max(y, d)
    return x, y


def _estado(a, b):
    """O que os golpes de status de `a` somam de dano por turno em `b` e quanto cortam do ataque físico dele."""
    n, soma, corta = set(a.nomes), 0, 1
    if b.hab == "Magic Guard" or b.hab == "Magic Bounce":
        return 0, 1
    if n & {"toxic", "toxicspikes"} and not {"Poison", "Steel"} & set(b.tipos) and b.hab not in ("Immunity", "Poison Heal", "Guts"):
        soma = .13
    if "willowisp" in n and "Fire" not in b.tipos and b.hab not in ("Guts", "Water Veil", "Flash Fire"):
        soma, corta = max(soma, .1), .55
    if "leechseed" in n and "Grass" not in b.tipos:
        soma += .11
    return soma, corta


def duelo(a, b):
    """(valor começando iguais, valor quando `a` entra levando um golpe), de 0 a 1: acima de .5, `a` ganha."""
    dab, pab = _melhor(a, b)
    dba, pba = _melhor(b, a)
    sa, ca = _estado(a, b)
    sb, cb = _estado(b, a)
    fisico = lambda x, y: sum(g[2] == "physical" for g in x.ataques) > len(x.ataques) / 2
    if ca < 1 and fisico(b, a):
        dba, pba = dba * .7, pba * .7
    if cb < 1 and fisico(a, b):
        dab, pab = dab * .7, pab * .7
    opcoes = [(0, dab, dba, pab, pba, None, None)]
    if a.sobe:
        x, px = _melhor(a, b, a.sobe)
        y, py = _melhor(b, a, None, a.sobe)
        opcoes.append((1, x, y, px, py, a.sobe, None))
    if b.sobe:
        x, px = _melhor(a, b, None, b.sobe)
        y, py = _melhor(b, a, b.sobe)
        opcoes.append((-1, x, y, px, py, None, b.sobe))

    def resolve(op, hp_a):
        prep, x, y, px, py, ua, ub = op
        vel = lambda l, s: l.v[5] * (1 if not s or not s.get(5) else (2 + s[5]) / 2 if s[5] > 0 else .66)
        va, vb = vel(a, ua), vel(b, ub)
        antes = 1 if va > vb else .5 if va == vb else 0
        ha, hb = hp_a, 1.0
        if prep == 1:                       # preparou um turno: levou um golpe
            ha -= dba
        if prep == -1:
            hb -= dab
        if ha <= 0:
            return 0.0
        if hb <= 0:
            return .5 + .5 * ha
        x, y = x + sa * .8, y + sb * .8
        if b.cura and x < b.cura * .85:     # quem se cura mais do que apanha não cai, mas ataca menos
            y *= 1 - x / b.cura
            x = .02
        if a.cura and y < a.cura * .85:
            x *= 1 - y / a.cura
            y = .02
        x, y = max(.001, x - max(0, b.resto)), max(.001, y - max(0, a.resto))
        y += max(0, -a.resto)               # Life Orb cobra de quem usa
        x += max(0, -b.resto)
        ta, tb = math.ceil(hb / x - .08), math.ceil(ha / y - .08)
        if b.item == "Focus Sash" and ta == 1 or b.hab == "Sturdy" and ta == 1:
            ta = 2
        if (a.item == "Focus Sash" or a.hab == "Sturdy") and tb == 1 and hp_a == 1:
            tb = 2
        ta, tb = max(1, min(ta, 30)), max(1, min(tb, 30))
        if px >= hb and antes < 1:
            antes = 1
        if py >= ha and antes > 0:
            antes = 0
        if ta >= 15 and tb >= 15:
            return .5
        ganha = lambda primeiro: ta <= tb if primeiro else ta < tb
        v = 0
        for primeiro, p in ((True, antes), (False, 1 - antes)):
            if not p:
                continue
            if ganha(primeiro):
                v += p * (.55 + .45 * max(0, min(1, ha - y * (ta - 1 if primeiro else ta))))
            else:
                v += p * (.45 - .45 * max(0, min(1, hb - x * (tb if primeiro else tb - 1))))
        return v

    def jogo(hp_a):
        meus = [resolve(o, hp_a) for o in opcoes if o[0] >= 0]
        r = max(meus)
        dele = [resolve(o, hp_a) for o in opcoes if o[0] < 0]
        return min([r] + dele)

    return jogo(1.0), jogo(1 - dba) if dba < 1 else 0.0
