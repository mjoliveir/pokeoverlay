"""Quanto compensa treinar cada Pokémon na campanha da região que está sendo jogada (guias "In-Game Tier" do Smogon)."""
import json

from . import texto
from .pokedb import SEED

# tier: (veredito, cor)
VEREDITO = {"S": ("Compensa muito", "bom"), "A": ("Compensa", "bom"), "Alto": ("Compensa", "bom"),
            "B": ("Compensa", "bom"), "Médio": ("Dá para usar", "medio"), "C": ("Dá para usar", "medio"),
            "Baixo": ("Compensa pouco", "ruim"), "D": ("Compensa pouco", "ruim"),
            "Mínimo": ("Não compensa", "ruim"), "E": ("Não compensa", "ruim")}
QUANDO = {"inicio": "Aparece logo no início", "cedo": "Aparece cedo", "meio": "Aparece no meio do jogo",
          "tarde": "Aparece tarde", "fim": "Só aparece no fim"}


class Tiers:
    def __init__(self):
        self.dados = json.loads((SEED / "tier.json").read_text("utf8"))
        self.lendarios = set(self.dados.pop("lendarios"))

    def _lista(self, pid, regiao):
        return self.dados.get(regiao, {}).get(str(pid), [])

    def curto(self, pid, regiao):
        """"A", "Alto"... ou "" se não há tier nessa região."""
        l = self._lista(pid, regiao)
        return l[0][0] if l and l[0][0] != "-" else ""

    @staticmethod
    def _condicoes(lista):
        """Junta condições do mesmo tier: "C virando Flareon ou Jolteon"."""
        por = {}
        for t, cond, _ in lista:
            por.setdefault(t, []).append(cond)
        out = []
        for t, conds in por.items():
            nomes = [c.removeprefix("virando ") for c in conds if c.startswith("virando ") and "," not in c]
            soltas = [c for c in conds if not c.startswith("virando ") or "," in c]
            if nomes:
                soltas.insert(0, "virando " + (", ".join(nomes[:-1]) + " ou " if nomes[1:] else "") + nomes[-1])
            out += [(t, c) for c in soltas]
        return out

    def de(self, pid, regiao):
        nome, jogos = texto.REGIOES[regiao]
        lista = self._lista(pid, regiao)
        fora = [f"{texto.REGIOES[r][0]} {c}" for r in texto.REGIOES if r != regiao and (c := self.curto(pid, r))]
        r = {"regiao": nome, "tier": "", "veredito": f"Sem tier em {nome}", "cor": "", "det": "", "mais": [],
             "fora": "Outras regiões: " + ", ".join(fora) if fora else "",
             "fonte": f"Tier: campanha de {' e '.join(jogos)}, segundo o Smogon. No PokeMMO pode variar."}
        if not lista:
            r["det"] = f"Fora da lista da campanha de {jogos[0]}"
        elif lista[0][0] == "-":
            r["det"] = "Só depois da liga ou em evento"
        else:
            r["tier"] = lista[0][0]
            r["veredito"], r["cor"] = VEREDITO[r["tier"]]
            r["det"] = QUANDO.get(lista[0][2], "")
            conds = self._condicoes(x for x in lista if x[0] != "-")
            if conds[0][1].startswith("lista"):
                r["mais"].append(f"Tier da {conds[0][1]}")
            elif conds[1:]:
                r["mais"] += [f"{t} {c}".strip() for t, c in conds]
            if pid in self.lendarios:
                r["mais"].append("Lendário: no PokeMMO a captura pode ser diferente")
        return r
