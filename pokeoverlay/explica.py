"""Explica um time em português: a estratégia, o que se ganha com ele e por que cada Pokémon está ali.

Tudo sai do próprio moveset e dos duelos simulados: nenhum texto é fixo de um Pokémon.
"""
import numpy as np

from .pokedb import TYPES
from .texto import TIPO
from .times import FUNCOES, LETRAS_FUNCAO

SOBE = {"Dragon Dance": "mais Ataque e Velocidade", "Swords Dance": "dobra o Ataque", "Nasty Plot": "dobra o Ataque Especial",
        "Calm Mind": "mais Ataque e Defesa Especiais", "Quiver Dance": "mais Ataque Especial, Defesa Especial e Velocidade",
        "Bulk Up": "mais Ataque e Defesa", "Shell Smash": "muito mais ataque e Velocidade", "Work Up": "mais ataque dos dois tipos",
        "Growth": "mais ataque dos dois tipos", "Curse": "mais Ataque e Defesa", "Belly Drum": "Ataque no máximo, pela metade da vida",
        "Agility": "dobra a Velocidade", "Rock Polish": "dobra a Velocidade", "Coil": "mais Ataque, Defesa e precisão",
        "Hone Claws": "mais Ataque e precisão", "Shift Gear": "mais Ataque e muito mais Velocidade",
        "Tail Glow": "muito mais Ataque Especial", "Cosmic Power": "mais defesas"}
CURA = ("Roost", "Recover", "Soft-Boiled", "Slack Off", "Synthesis", "Morning Sun", "Moonlight", "Milk Drink", "Heal Order", "Pain Split",
        "Rest", "Wish", "Drain Punch", "Giga Drain")
STATUS = {"Toxic": "envenena com Toxic", "Will-O-Wisp": "queima com Will-O-Wisp, que corta o Ataque pela metade",
          "Thunder Wave": "paralisa com Thunder Wave", "Spore": "faz dormir com Spore", "Sleep Powder": "faz dormir com Sleep Powder",
          "Leech Seed": "suga vida com Leech Seed", "Yawn": "força trocas com Yawn", "Stun Spore": "paralisa com Stun Spore"}
GANHA = .5


def junta(nomes, mais=0):
    nomes = list(nomes)
    if mais:
        return ", ".join(nomes) + f" e mais {mais}"
    return " e ".join([", ".join(nomes[:-1]), nomes[-1]] if len(nomes) > 1 else nomes)


def maiuscula(t):
    return t[:1].upper() + t[1:]


class Explicador:
    def __init__(self, motor, tier):
        self.m, self.tier = motor, tier

    # ------------------------------------------------------------ peças
    def nome(self, i): return self.m.nome(self.m.sets[i]["k"])
    def faz(self, i, letras): return any(c in self.m.sets[i]["p"] for c in letras)
    def golpes(self, i): return [g[0] for g in self.m.sets[i]["g"]]
    def item(self, i): return (self.m.sets[i]["i"] or [""])[0]
    def tem(self, i, nomes): return next((g for g in self.golpes(i) if g in nomes), None)

    def vence(self, t):
        """Por adversário do tier, se alguém de `t` ganha dele."""
        d = self.m.contra[self.tier]
        return (d[t] >= GANHA).any(0) if len(t) else np.zeros(d.shape[1], bool)

    def alvos(self, quais, quantos=4):
        """Nomes dos adversários marcados em `quais`, os mais usados primeiro."""
        p = self.m.peso[self.tier]
        ordem = sorted(np.nonzero(quais)[0], key=lambda j: -p[j])
        nomes = [self.m.nome(self.m.alvos[self.m.col[self.tier][j]][1]) for j in ordem]
        return junta(nomes[:quantos], max(0, len(nomes) - quantos))

    def estilo(self, t):
        muros = sum(self.faz(i, "DE") for i in t)
        return "Defensivo" if muros >= 4 else "Ofensivo" if muros <= 1 else "Equilibrado"

    # ------------------------------------------------------------ a estratégia
    def plano(self, t):
        """[(momento, o que fazer)]"""
        nome, melhor = self.nome, lambda c: max(c, key=lambda i: self.m.nota[i])
        pedra, chao = [i for i in t if self.faz(i, "r")], [i for i in t if self.faz(i, "k")]
        troca = [i for i in t if self.faz(i, "v")]
        sobe = [i for i in t if self.faz(i, "u") and self.tem(i, SOBE)]
        fecha = melhor(sobe) if sobe else None
        out, abre = [], None
        if pedra:
            abre = melhor(pedra)
            s = f"Comece com {nome(abre)} e use Stealth Rock: cada Pokémon que o rival colocar em campo já entra perdendo vida."
        elif chao:
            abre = melhor(chao)
            s = f"Comece com {nome(abre)} e espalhe {self.tem(abre, ('Spikes', 'Toxic Spikes'))}: quem entrar pisando no chão sofre."
        else:
            abre = melhor(troca or t)
            g = self.tem(abre, ("U-turn", "Volt Switch", "Baton Pass"))
            s = f"Comece com {nome(abre)}" + (f" e use {g} para ver o que o rival tem e sair batendo." if g else ", o mais seguro do time.")
        outro = next((i for i in chao if i != abre), None)
        if pedra and outro is not None:
            g = self.tem(outro, ("Spikes", "Toxic Spikes"))
            s += f" {nome(outro)} completa com {g}" + (", que envenena quem entra." if g == "Toxic Spikes" else ", que também fere quem entra.")
        out.append(("Começo", s))

        meio = []
        fis, esp = [i for i in t if self.faz(i, "D")], [i for i in t if self.faz(i, "E")]
        if fis and esp:
            b = melhor(esp)
            a = melhor([i for i in fis if i != b] or fis)
            meio.append(f"Contra golpe físico entre com {nome(a)}; contra especial, com {nome(b)}." if a != b else
                        f"{nome(a)} aguenta golpes físicos e especiais: é para onde você corre no aperto.")
        elif fis or esp:
            meio.append(f"{nome(melhor(fis or esp))} é quem recebe os golpes {'físicos' if fis else 'especiais'}.")
        gasta = [i for i in t if self.tem(i, STATUS)]
        if gasta:
            i = melhor(gasta)
            meio.append(f"{nome(i)} {STATUS[self.tem(i, STATUS)]} e vai cansando o rival.")
        sai = [i for i in troca if i != abre]
        if sai:
            i = melhor(sai)
            meio.append(f"{nome(i)} sai com {self.tem(i, ('U-turn', 'Volt Switch', 'Baton Pass'))} e traz o atacante certo sem perder o turno.")
        forca = [i for i in t if self.item(i) in ("Choice Band", "Choice Specs") and i != fecha]
        if forca:
            i = melhor(forca)
            meio.append(f"{nome(i)}, com {self.item(i)}, abre buraco nos mais resistentes.")
        if meio:
            out.append(("Meio", " ".join(meio)))

        rapido = [i for i in t if self.item(i) == "Choice Scarf"] or [i for i in t if self.faz(i, "x") and self.faz(i, "FM")]
        if fecha is not None:
            g = self.tem(fecha, SOBE)
            s = f"Com o rival gasto, entre com {nome(fecha)}, use {g} ({SOBE[g]}) e termine a luta."
            resto = [i for i in rapido if i != fecha]
            if resto:
                s += f" Se ele cair, {nome(melhor(resto))} é rápido para limpar o que sobrar."
        elif rapido:
            s = f"Com o rival gasto, {nome(melhor(rapido))} bate antes de quase todos e limpa o que sobrar."
        else:
            forte = [i for i in t if self.faz(i, "FM")] or t
            s = f"O time ganha no cansaço: guarde {nome(melhor(forte))} inteiro para o final."
        out.append(("Fim", s))
        final = nome(fecha) if fecha is not None else nome(melhor(rapido)) if rapido else "os atacantes"
        arma = "armadilhas no chão" if pedra or chao else ""
        cansa = " e ".join(x for x in (arma, "dano aos poucos" if gasta else "") if x) or "trocas certas"
        ideia = {"Ofensivo": f"Atacar desde o começo, sem dar tempo ao rival, até {final} poder terminar.",
                 "Defensivo": f"Aguentar tudo e vencer no cansaço, com {cansa}, até {final} poder terminar.",
                 "Equilibrado": f"Aguentar os golpes perigosos, gastar o rival com {cansa} e deixar {final} terminar."}[self.estilo(t)]
        return [("Ideia", ideia)] + out

    # ------------------------------------------------------------ por que cada um
    def papel(self, i):
        """O que este moveset faz, do mais importante para o menos."""
        out, item = [], self.item(i)
        if self.faz(i, "r"):
            out.append("põe Stealth Rock")
        if g := self.tem(i, ("Spikes", "Toxic Spikes")):
            out.append(f"espalha {g}")
        if g := self.tem(i, ("Defog", "Rapid Spin")):
            out.append(f"tira as armadilhas do seu lado com {g}")
        if g := self.tem(i, SOBE):
            out.append(f"usa {g} ({SOBE[g]}) para virar a luta")
        if item in ("Choice Band", "Choice Specs"):
            out.append(f"bate muito forte com {item}")
        elif item == "Choice Scarf":
            out.append("passa na frente dos mais rápidos com Choice Scarf")
        if self.faz(i, "D") or self.faz(i, "E"):
            out.append("aguenta golpes " + ("físicos e especiais" if self.faz(i, "D") and self.faz(i, "E") else
                                           "físicos" if self.faz(i, "D") else "especiais"))
        if g := self.tem(i, ("U-turn", "Volt Switch", "Baton Pass")):
            out.append(f"sai com {g} sem perder o turno")
        if g := self.tem(i, STATUS):
            out.append(STATUS[g])
        if self.faz(i, "p") and (g := self.tem(i, PRIORIDADE)):
            out.append(f"ataca primeiro com {g}")
        if self.faz(i, "c") and (g := self.tem(i, CURA)):
            out.append(f"se cura com {g}")
        if not out:
            out.append(f"bate forte com {item}" if item and self.faz(i, "FM") else "é atacante")
        return out[:3]

    def protege(self, i, t):
        """(colega, tipos) que mais ganha com ele: fraquezas do colega que este aguenta."""
        f, melhor = self.m.fraco, (None, [])
        for c in t:
            if c != i:
                tipos = [TYPES[j] for j in np.nonzero((f[c] > 0) & (f[i] < 0))[0]]
                if len(tipos) > len(melhor[1]):
                    melhor = (c, tipos)
        return melhor

    def porque(self, i, t, seus):
        """Por que ele está no time. `seus`: os que já eram do jogador, para mostrar o que este acrescenta."""
        novo, d = i not in seus, self.m.contra[self.tier][i] >= GANHA
        frases = [maiuscula(junta(self.papel(i))) + "."]
        outros = [x for x in t if x != i]
        buraco = d & ~self.vence(seus) if novo and seus else np.zeros(len(d), bool)
        so_ele = d & ~self.vence(outros)
        if buraco.any():
            frases.append(f"Ganha de quem os seus não seguram: {self.alvos(buraco)}.")
        elif so_ele.any():
            frases.append(f"É o único do time que ganha de {self.alvos(so_ele, 3)}.")
        elif d.any():
            frases.append(f"Ganha de {self.alvos(d, 3)}.")
        else:
            frases.append(f"Não ganha de ninguém do {self.tier} no um contra um.")
        c, tipos = self.protege(i, [x for x in seus if x != i] if novo and seus else outros)
        if tipos:
            frases.append(f"Aguenta {junta([TIPO[x] for x in tipos[:3]])}, que machuca{'m' if len(tipos) > 1 else ''} {self.nome(c)}.")
        return " ".join(frases)

    # ------------------------------------------------------------ o que se ganha
    def funcoes(self, t):
        return {c for c, _, _ in FUNCOES if any(self.faz(i, c) for i in t)} if t else set()

    def vantagem(self, t, hoje):
        v, total = int(self.vence(t).sum()), len(self.vence(t))
        s = f"Tem resposta para {v} dos {total} Pokémon do {self.tier}"
        if not hoje:
            return s + "."
        s += f"; o seu de hoje, para {int(self.vence(hoje).sum())}."
        novas = self.funcoes(t) - self.funcoes(hoje)
        if novas:
            s += f" Passa a ter {junta([n for c, _, n in FUNCOES if c in novas][:4])}."
        return s

    def cuidado(self, t):
        perde, f = ~self.vence(t), self.m.fraco[t]
        partes = []
        if perde.any():
            partes.append(f"Ninguém do time ganha sozinho de {self.alvos(perde, 3)}.")
        tipos = [TIPO[TYPES[j]] for j in range(len(TYPES)) if (f[:, j] > 0).sum() >= 3 and (f[:, j] > 0).sum() > (f[:, j] < 0).sum()]
        if tipos:
            partes.append(f"Três ou mais são fracos a {junta(tipos)}.")
        return " ".join(partes)

    def fora(self, saem):
        """Por que não manter estes."""
        total = len(self.m.col[self.tier])
        return " ".join(f"{self.nome(i)} ganha de só {int((self.m.contra[self.tier][i] >= GANHA).sum())} dos {total}." for i in saem)

    def time(self, t, seus=(), hoje=()):
        seus = list(seus)
        return {"novos": [i for i in t if i not in seus], "estilo": self.estilo(t), "plano": self.plano(t), "vantagem": self.vantagem(t, list(hoje)), "cuidado": self.cuidado(t),
                "cada": [(i, self.porque(i, t, seus)) for i in t]}


PRIORIDADE = ("Extreme Speed", "Bullet Punch", "Mach Punch", "Aqua Jet", "Ice Shard", "Sucker Punch", "Shadow Sneak", "Vacuum Wave",
              "Quick Attack", "Fake Out")
