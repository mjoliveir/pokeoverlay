"""Busca geral e páginas de golpes, habilidades, itens, tipos, naturezas e locais.

As páginas saem como listas de blocos simples ({"t": "p", "x": ...}); o painel do computador e o do celular desenham
os mesmos blocos. Chaves têm a forma "golpe:flamethrower"; Pokémon são só o número, "94".
"""
import json
import re

from . import texto
from .pokedb import SEED, TYPES, effectiveness
from .tier import ORDEM, VEREDITO, Tiers

FILTROS = [("tudo", "Tudo"), ("pokemon", "Pokémon"), ("golpe", "Golpes"), ("habilidade", "Habilidades"),
           ("item", "Itens"), ("local", "Locais"), ("tipo", "Tipos"), ("natureza", "Naturezas")]
NOME = {"golpe": "Golpe", "habilidade": "Habilidade", "item": "Item", "local": "Local", "tipo": "Tipo",
        "natureza": "Natureza", "pokemon": "Consulta"}
CLASSE = {"physical": "Físico", "special": "Especial", "status": "Status"}
DE_CLASSE = {"physical": "físico", "special": "especial", "status": "de status"}
GRUPOS = [("nivel", "Por nível"), ("tm", "TM/HM"), ("ovo", "Ovo"), ("tutor", "Tutor")]
CATEGORIA_ITEM = {"Hold items": "Item para segurar", "Medicine": "Remédio", "Berries": "Berry",
                  "Battle items": "Item de batalha", "Pokeballs": "Poké Bola", "General items": "Item geral"}
# Nomes que o jogo ainda usa e o site já trocou (os que só mudam espaço ou hífen a busca já resolve).
ANTIGOS = {"feint-attack": "Faint Attack", "vise-grip": "ViceGrip", "high-jump-kick": "Hi Jump Kick",
           "smelling-salts": "SmellingSalt"}
MUITOS = 40


def norm(s):
    s = s.lower()
    for a, b in zip("áàâãéêíóôõúç", "aaaaeeiooouc"):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9♀♂]", "", s)


class Guia:
    def __init__(self, db):
        self.db, self.tiers = db, Tiers()
        self.dados = json.loads((SEED / "guia.json").read_text("utf8"))
        self.por = {k: {x["slug"]: x for x in v} for k, v in self.dados.items()}
        self._golpe = {norm(x["nome"]): x["slug"] for x in self.dados["golpe"]}
        self._golpe |= {norm(v): k for k, v in ANTIGOS.items()}
        self._hab = {norm(x["nome"]): x["slug"] for x in self.dados["habilidade"]}
        self.indice = []            # (tipo, chave, nome, [formas de achar], detalhe, tipos)
        add = lambda tipo, chave, nome, formas, det="", tipos=(): self.indice.append(
            (tipo, chave, nome, [norm(f) for f in formas if f], det, list(tipos)))
        for p in db.index:
            add("pokemon", str(p["id"]), p["name"], [p["name"]], "", p["types"])
        for m in self.dados["golpe"]:
            poder = f", poder {m['poder']}" if m["poder"] else ""
            add("golpe", f"golpe:{m['slug']}", m["nome"], [m["nome"], ANTIGOS.get(m["slug"]), m["tm"]],
                f"Golpe {DE_CLASSE[m['cat']]}{poder}" + (f", {m['tm']}" if m["tm"] else ""), [m["tipo"]])
        for t in TYPES:
            add("tipo", f"tipo:{t}", texto.TIPO[t], [texto.TIPO[t], t], "Tipo", [t])
        for a in self.dados["habilidade"]:
            add("habilidade", f"habilidade:{a['slug']}", a["nome"], [a["nome"]], "Habilidade")
        for i in self.dados["item"]:
            add("item", f"item:{i['slug']}", i["nome"], [i["nome"]], CATEGORIA_ITEM.get(i["cat"], "Item"))
        for n in self.dados["natureza"]:
            add("natureza", f"natureza:{n['slug']}", n["nome"], [n["nome"]], "Natureza: " + self._natureza(n))
        for lo in self.dados["local"]:
            add("local", f"local:{lo['slug']}", lo["nome"], [lo["nome"], lo["nome"].replace("Route", "Rota")],
                f"Local em {texto.REGIOES[lo['regiao']][0]}")

    @staticmethod
    def _natureza(n):
        if n["sobe"] == n["desce"]:
            return "não muda nada"
        return f"mais {texto.STATUS[n['sobe']]}, menos {texto.STATUS[n['desce']]}"

    def nome(self, chave):
        tipo, _, slug = str(chave).partition(":")
        if not slug:
            return self.db.by_id[int(tipo)]["name"]
        return texto.TIPO[slug] if tipo == "tipo" else self.por[tipo][slug]["nome"]

    @staticmethod
    def rotulo(chave):
        """O que é a página aberta, para o botão do topo."""
        return NOME[chave.partition(":")[0] if isinstance(chave, str) else "pokemon"]

    def golpe_por_nome(self, nome):
        s = self._golpe.get(norm(nome))
        return s and f"golpe:{s}"

    def habilidade_por_nome(self, nome):
        s = self._hab.get(norm(nome))
        return s and f"habilidade:{s}"

    # ------------------------------------------------------------ busca
    def buscar(self, termo, filtro="tudo", regiao=None, limite=60):
        """Resultados como blocos "item", os mais parecidos primeiro. Sem termo, lista o filtro escolhido."""
        t = norm(termo)
        cand = [x for x in self.indice if filtro in ("tudo", x[0])]
        aqui = lambda x: 0 if x[0] != "local" or not regiao or x[1].startswith(f"local:{regiao}-") else 1
        if not t:
            if filtro == "tudo":
                return []
            achou = sorted(cand, key=aqui)
        elif t.isdigit() and filtro in ("tudo", "pokemon"):
            achou = [x for x in cand if x[1] == str(int(t))]
        else:
            notas = []
            for i, x in enumerate(cand):
                n = min((0 if f == t else 1 if f.startswith(t) else 2 if t in f else 9) for f in x[3])
                if n < 9:
                    notas.append((n, aqui(x), i, x))
            achou = [x[-1] for x in sorted(notas, key=lambda n: n[:3])]
        return [{"t": "item", "x": nome, "det": self._tier(chave) if tipo == "pokemon" else det, "tipos": tipos,
                 "a": "abrir", "v": chave} for tipo, chave, nome, _, det, tipos in achou[:limite]]

    def _tier(self, pid):
        t = self.tiers.de(int(pid))
        return f"{t['tier']} no PvP: {t['veredito'].lower()}" if t["tier"] else f"{t['veredito']} no PvP" if t["cor"] else ""

    def buscar_ou_tudo(self, termo, filtro, regiao=None):
        """Se o filtro escolhido não tem nada com esse nome, mostra o que existe nos outros."""
        res = self.buscar(termo, filtro, regiao)
        if not res and filtro != "tudo" and (res := self.buscar(termo, "tudo", regiao)):
            res.insert(0, {"t": "p", "x": f"Nada em {dict(FILTROS)[filtro]}. Achei nos outros:", "c": "fraco"})
        return res

    # ------------------------------------------------------------ tier list
    def tier_list(self, escolhido, com_todos=True):
        """Blocos da aba Tiers. `escolhido` é "OU", "UU", "NU" ou "todos"."""
        tiers = ORDEM[:-1]
        if escolhido not in tiers and not com_todos:
            escolhido = tiers[0]
        opcoes = ([["todos", "Todos", escolhido not in tiers, False]] if com_todos else []) + [
            [t, t, t == escolhido, False] for t in tiers]
        v = [{"t": "opcoes", "a": "tier", "v": opcoes}]
        for t in [escolhido] if escolhido in tiers else tiers:
            quem = self.tiers.lista(t, self.db.by_id)
            veredito, cor, det = VEREDITO[t]
            v += [{"t": "selo", "tier": t, "x": veredito, "c": cor},
                  {"t": "p", "x": f"{det}. {len(quem)} Pokémon.", "c": "fraco"},
                  {"t": "grade", "a": "abrir", "v": [[str(p), n, tipos] for p, n, tipos in quem]}]
        v.append({"t": "p", "c": "nota", "x": f"PvP do PokeMMO em {self.tiers.mes}, pelo fórum oficial. Muda todo mês. Quem não "
                  "aparece não tem tier, e alguns lendários ficam fora das listas oficiais."})
        return v

    # ------------------------------------------------------------ páginas
    def pagina(self, chave, contra=None, grupo=None, tudo=False, regiao="hoenn", erro=False):
        """Blocos da página. `contra` é (nome, tipos) do adversário na tela, se houver."""
        tipo, _, slug = chave.partition(":")
        v = [{"t": "h", "x": self.nome(chave)}]
        getattr(self, "_" + tipo + "_pag")(v, slug, contra, grupo, tudo, regiao, erro)
        return v

    def _poke(self, pid, det=""):
        p = self.db.by_id[pid]
        return {"t": "item", "x": p["name"], "det": det, "tipos": p["types"], "a": "abrir", "v": str(pid)}

    @staticmethod
    def _corta(v, itens, tudo):
        v += itens if tudo else itens[:MUITOS]
        if len(itens) > MUITOS and not tudo:
            v.append({"t": "botao", "x": f"Mostrar todos ({len(itens)})", "a": "tudo", "v": "1"})

    @staticmethod
    def _contra_quem(v, tipo, contra):
        for titulo, ms in (("Dano dobrado em", (2,)), ("Pouco dano em", (.5,)), ("Não afeta", (0,))):
            ts = [(t, "") for t in TYPES if effectiveness(tipo, [t]) in ms]
            if ts:
                v += [{"t": "h", "x": titulo}, {"t": "tipos", "v": ts}]
        if contra:
            m = effectiveness(tipo, contra[1])
            v.insert(1, {"t": "p", "x": f"{texto.vezes(m)} contra {contra[0]}, que está na batalha",
                         "c": "bom" if m > 1 else "ruim" if m < 1 else "forte"})

    def _golpe_pag(self, v, slug, contra, grupo, tudo, regiao, erro):
        m = self.por["golpe"][slug]
        v.append({"t": "tipos", "v": [(m["tipo"], "")], "fim": CLASSE[m["cat"]]})
        if m["cat"] != "status":
            self._contra_quem(meio := [None], m["tipo"], contra)
        else:
            meio = [None]
        if meio[1:] and meio[1]["t"] == "p":
            v.append(meio.pop(1))
        efeito = m["efeito"] or ("Causa dano, sem efeito extra." if m["cat"] != "status" else "–")
        v += [{"t": "linha", "n": "Poder", "x": str(m["poder"] or "–")},
              {"t": "linha", "n": "Precisão", "x": f"{m['prec']}%" if m["prec"] else "–"},
              {"t": "linha", "n": "PP", "x": str(m["pp"])}]
        if m["prio"]:
            v.append({"t": "linha", "n": "Prioridade", "x": f"{m['prio']:+d}"})
        if m["chance"]:
            v.append({"t": "linha", "n": "Chance", "x": f"{m['chance']}% de causar o efeito"})
        if m["tm"]:
            v.append({"t": "linha", "n": "Máquina", "x": f"{m['tm']} em Black 2 e White 2"})
        v += [{"t": "h", "x": "Efeito"}, {"t": "p", "x": efeito}] + meio[1:]
        grupos = [(k, n) for k, n in GRUPOS if m["quem"].get(k)]
        v.append({"t": "h", "x": "Quem aprende"})
        if not grupos:
            v.append({"t": "p", "x": "Nenhum Pokémon aprende em Black 2 e White 2.", "c": "fraco"})
            return
        atual = grupo if grupo in dict(grupos) else grupos[0][0]
        v.append({"t": "opcoes", "a": "grupo", "v": [[k, f"{n} ({len(m['quem'][k])})", k == atual, False]
                                                    for k, n in grupos]})
        quem = m["quem"][atual]
        self._corta(v, [self._poke(x[0], f"Nível {x[1]}") if atual == "nivel" else self._poke(x) for x in quem], tudo)
        v.append({"t": "p", "x": "Valores da 5ª geração. Alguns podem ser diferentes no PokeMMO.", "c": "nota"})

    def _habilidade_pag(self, v, slug, contra, grupo, tudo, regiao, erro):
        a = self.por["habilidade"][slug]
        v += [{"t": "p", "x": a["efeito"]}, {"t": "h", "x": "Quem tem"}]
        self._corta(v, [self._poke(p, "Oculta" if o else "") for p, o in a["quem"]], tudo)

    def _item_pag(self, v, slug, contra, grupo, tudo, regiao, erro):
        i = self.por["item"][slug]
        v += [{"t": "p", "x": CATEGORIA_ITEM.get(i["cat"], "Item"), "c": "fraco"},
              {"t": "p", "x": i["efeito"] or "O Pokémon DB não descreve este item."}]
        if i["quem"]:
            v += [{"t": "h", "x": "Pokémon selvagens que seguram"},
                  {"t": "p", "x": "Chance nos jogos originais. O PokeMMO pode mudar.", "c": "nota"}]
            self._corta(v, [self._poke(p, f"{r}% de chance") for p, r in i["quem"]], tudo)

    def _natureza_pag(self, v, slug, contra, grupo, tudo, regiao, erro):
        n = self.por["natureza"][slug]
        if n["sobe"] == n["desce"]:
            v.append({"t": "p", "x": "Não aumenta nem diminui nenhum status."})
            return
        v += [{"t": "linha", "n": "Aumenta", "x": f"{texto.STATUS[n['sobe']]} em 10%", "c": "bom"},
              {"t": "linha", "n": "Diminui", "x": f"{texto.STATUS[n['desce']]} em 10%", "c": "ruim"}]

    def _tipo_pag(self, v, t, contra, grupo, tudo, regiao, erro):
        v.append({"t": "tipos", "v": [(t, "")]})
        parte = [None]
        self._contra_quem(parte, t, contra)
        v += parte[1:]
        v.append({"t": "h", "x": "Quando ele defende"})
        for titulo, m in (("Fraco contra", 2), ("Resiste a", .5), ("Imune a", 0)):
            ts = [(x, "") for x in TYPES if effectiveness(x, [t]) == m]
            if ts:
                v.append({"t": "linha", "n": titulo, "tipos": ts})
        ms = sorted((m for m in self.dados["golpe"] if m["tipo"] == t), key=lambda m: (-m["poder"], m["nome"]))
        v.append({"t": "h", "x": f"Golpes ({len(ms)})"})
        v.append({"t": "golpes", "v": [["", m["nome"], t, m["cat"], str(m["poder"] or "–"), str(m["prec"] or "–")]
                                       for m in ms]})

    def _local_pag(self, v, slug, contra, grupo, tudo, regiao, erro):
        lo = self.por["local"][slug]
        nome, jogos = texto.REGIOES[lo["regiao"]]
        v.append({"t": "p", "x": f"{nome}, em {' e '.join(jogos)}", "c": "fraco"})
        d = self.db.cached(f"local:{slug}")
        if d is None:
            v.append({"t": "espera", "v": f"local:{slug}", "erro": erro})
            return
        if not d["encontros"]:
            v.append({"t": "p", "x": "O Pokémon DB não lista Pokémon selvagens aqui neste jogo."})
            return
        antes = None
        for area, metodo, pid, niveis, chance in d["encontros"]:
            if (area, metodo) != antes:
                antes = (area, metodo)
                v.append({"t": "h", "x": texto.METODO.get(metodo, metodo) + (f" ({area})" if area else "")})
            v.append(self._poke(pid, f"Nível {niveis}" + (f", {chance}" if chance else "")))
        v.append({"t": "p", "x": "Encontros do jogo original. O PokeMMO muda alguns.", "c": "nota"})
