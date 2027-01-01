"""Tier competitivo de cada Pokémon no PvP do PokeMMO, para saber se compensa investir nele."""
import json

from .pokedb import SEED

ORDEM = ["OU", "UU", "NU", ""]          # do mais forte ao mais fraco; "" é sem tier
VEREDITO = {"OU": ("Compensa muito", "bom", "Entre os mais usados"),
            "UU": ("Compensa", "certo", "Um degrau abaixo dos melhores"),
            "NU": ("Compensa pouco", "medio", "Só serve no tier mais fraco"),
            "": ("Não compensa", "ruim", "Quase ninguém usa")}

# As formas do Rotom têm tier próprio, mas dividem o número e o desenho com ele.
ROTOM = {"Rotom-Heat": "Fire", "Rotom-Wash": "Water", "Rotom-Frost": "Ice", "Rotom-Fan": "Flying", "Rotom-Mow": "Grass"}


class Tiers:
    def __init__(self):
        d = json.loads((SEED / "tier.json").read_text("utf8"))
        self.mes, self.tier, self.vira, self.lendarios = d["mes"], d["tier"], d["vira"], set(d["lendarios"])

    def curto(self, pid):
        """O tier que ele alcança, já contando as evoluções; "" se nenhum."""
        pid = str(pid)
        return min([self.tier.get(pid, "")] + [t for t, _ in self.vira.get(pid, [])], key=ORDEM.index)

    def lista(self, tier, by_id):
        """Quem está neste tier, sem contar evoluções, em ordem alfabética: [(número, nome, tipos)]."""
        out = [(int(p), by_id[int(p)]["name"], by_id[int(p)]["types"]) for p, t in self.tier.items() if t == tier]
        out += [(479, n, ["Electric", ROTOM[n]]) for t, n in self.vira.get("479", []) if t == tier and n in ROTOM]
        return sorted(out, key=lambda x: x[1])

    def de(self, pid):
        proprio, vira, melhor = self.tier.get(str(pid), ""), self.vira.get(str(pid), []), self.curto(pid)
        veredito, cor, det = VEREDITO[melhor]
        mais = []
        if not melhor and pid in self.lendarios:
            veredito, cor, det = "Sem tier confirmado", "", "Lendário fora das listas oficiais"
        elif melhor != proprio:
            det = "Virando " + self._ou(n for t, n in vira if t == melhor)
        for t in ORDEM[ORDEM.index(melhor) + (melhor != proprio):-1]:
            nomes = [n for t2, n in vira if t2 == t]
            if nomes:
                mais.append(f"{t} virando {self._ou(nomes)}")
        if proprio and proprio != melhor:
            mais.append(f"{proprio} sem evoluir")
        return {"tier": melhor, "veredito": veredito, "cor": cor, "det": det, "mais": mais,
                "fonte": f"Tier: PvP do PokeMMO em {self.mes}, pelo fórum oficial. Pode mudar todo mês."}

    @staticmethod
    def _ou(nomes):
        nomes = list(nomes)
        return ", ".join(nomes[:-1]) + (" ou " if nomes[1:] else "") + nomes[-1]
