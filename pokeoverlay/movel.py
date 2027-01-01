"""Cérebro da versão Android: recebe quadros da tela e ações do toque, e devolve o painel pronto em JSON.

As regras e os dados são os mesmos do computador; só a aparência, em HTML, é outra.
"""
import base64
import io
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

from . import texto
from .batalha import Batalha, Regiao, chave_apelido
from .guia import FILTROS, Guia
from .pokedb import CACHE, CHART, PokeDB, confrontos, effectiveness
from .system import android
from .vision import Reader, find_plates

log = logging.getLogger("pokeoverlay")
TIERS = "Tiers"
ABAS = ["Resumo", "Golpes", "Evolução", "Locais", "Dados", TIERS]


class Motor:
    def __init__(self, ponte):
        """`ponte` é o app: ler(bytes, largura, altura) -> JSON com as linhas de texto; mudou() avisa que há tela nova."""
        self.ponte = android.leitor = ponte
        self.db = PokeDB()
        self.guia = Guia(self.db)
        self.arq = CACHE / "config.json"
        self.prefs = {"apelidos": {}, "regiao": "hoenn"}
        try:
            self.prefs.update(json.loads(self.arq.read_text("utf8")))
        except (OSError, ValueError):
            pass
        self.reader = Reader(self.db)
        self.batalha = Batalha(self.prefs["apelidos"])
        self.regiao = Regiao(self.prefs["regiao"])
        self.site, self.imgs = ThreadPoolExecutor(1), ThreadPoolExecutor(2)
        self.pedidos, self.erros, self.sprites = set(), {}, {}
        self.lado, self.pos, self.consulta = "adv", 0, None
        self.aba, self.grupo, self.regiao_vista = "Resumo", None, None
        self.tier, self._aba_antes = "OU", "Resumo"
        self.buscando, self.termo, self.nomear = False, "", None
        self.filtro, self.tudo, self.pilha, self.volta = "tudo", False, [], False
        self._inimigos, self._t_linhas = set(), -99.0

    # ------------------------------------------------------------ leitura
    def quadro(self, dados, passo, largura, altura, x0=0, y0=0, x1=0, y1=0):
        """Lê uma captura RGBA. Devolve se há batalha; se algo mudou, avisa o app.

        A captura é um quadrado com a tela, de (largura, altura), centralizada nele. (x0, y0, x1, y1) é onde está o nosso
        painel na tela: ele sai na captura e o texto dele não pode ser lido como do jogo.
        """
        a = np.frombuffer(bytes(dados), np.uint8).reshape(-1, passo)
        lado = len(a)
        k = lado / max(largura, altura)
        largura, altura = round(largura * k), round(altura * k)
        x, y = (lado - largura) // 2, (lado - altura) // 2
        a = a[y:y + altura, x * 4:(x + largura) * 4].reshape(altura, largura, 4)[:, :, :3].copy()
        x0, y0, x1, y1 = (max(0, round(v * k)) for v in (x0, y0, x1, y1))
        a[y0:y1, x0:x1] = 96
        menor = min(largura, altura)
        if menor > 1260:        # telas de altíssima resolução: reduzir não perde nitidez e poupa bateria
            k = 1080 / menor
            a = np.asarray(Image.fromarray(a).resize((round(largura * k), round(altura * k)),
                                                                          Image.BILINEAR))
        return self.imagem(a)

    def imagem(self, a, agora=None):
        agora = time.monotonic() if agora is None else agora
        antes = self._resumo_do_estado()
        adv, meus = self.reader.battle(a, android.linhas)
        # A tela inteira custa mais: fora da batalha de vez em quando, e nela quase nunca, porque o local não muda.
        if agora - self._t_linhas > (30 if adv or meus else 4):
            self._t_linhas = agora
            linhas = android.linhas(a)
            regs, nome = self.reader.region_lines(linhas, a.shape[0])
            if self.regiao.atualizar(regs, nome) and self.prefs["regiao"] != self.regiao.atual:
                self.prefs["regiao"] = self.regiao.atual
                self._salvar()
            if not adv and not meus:
                adv, meus = self.reader.battle_lines(a, linhas)
        if (CACHE / "depurar").exists():        # só o teste cria: guarda o que o app viu e o que entendeu
            Image.fromarray(a).save(CACHE / "quadro.png")
            with (CACHE / "leituras.txt").open("a", encoding="utf8") as f:
                f.write(f"{agora:.1f} {a.shape} {find_plates(a)} {adv} {meus}\n")
        nova = self.batalha.atualizar(adv, meus, agora)
        if adv or meus:
            ids = {g["id"] for g in self._grupos("adv")}
            if nova or (ids - self._inimigos and self.lado == "meu"):
                self.lado, self.pos = "adv", 0
            if nova:
                self.consulta, self.pilha = None, []
                self._sair_dos_tiers()
            self._inimigos = ids
            for g in self._grupos("adv") + self._grupos("meu"):
                if g["id"]:
                    self._pedir(g["id"])
        if antes != self._resumo_do_estado():
            self.ponte.mudou()
        return self.batalha.ativa

    def _resumo_do_estado(self):
        return json.dumps([self._grupos("adv"), self._grupos("meu"), self.batalha.ativa, self.regiao.atual,
                           self.regiao.local, self.lado, self.pos], default=str)

    # ------------------------------------------------------------ dados
    def _salvar(self):
        try:
            self.arq.write_text(json.dumps(self.prefs, ensure_ascii=False), "utf8")
        except OSError:
            log.exception("não deu para salvar as preferências")

    def _pedir(self, pid):
        if self.db.completo(pid) or pid in self.pedidos or time.monotonic() - self.erros.get(pid, -99) < 15:
            return
        self.pedidos.add(pid)

        def tarefa():
            try:
                self.db.fetch(pid, self.ponte.mudou)
                self.erros.pop(pid, None)
            except Exception as e:
                log.warning("página %s: %r", pid, e)
                self.erros[pid] = time.monotonic()
            self.pedidos.discard(pid)
            self.ponte.mudou()
        self.site.submit(tarefa)

    @staticmethod
    def _aparar(arq):
        """O desenho do site tem uma borda vazia larga: sem ela, o Pokémon ocupa o espaço todo."""
        with Image.open(arq) as im:
            im = im.convert("RGBA")
        out = io.BytesIO()
        im.crop(im.getchannel("A").getbbox()).save(out, "PNG")
        return out.getvalue()

    def _sprite(self, pid):
        if pid not in self.sprites:
            f = self.db.sprite_path(pid)
            if f.exists():
                self.sprites[pid] = "data:image/png;base64," + base64.b64encode(self._aparar(f)).decode()
            elif ("img", pid) not in self.pedidos:
                self.pedidos.add(("img", pid))

                def tarefa():
                    try:
                        self.db.fetch_sprite(pid)
                        self.ponte.mudou()
                    except Exception as e:
                        log.warning("desenho %s: %r", pid, e)
                self.imgs.submit(tarefa)
        return self.sprites.get(pid, "")

    # ------------------------------------------------------------ toques
    def acao(self, nome, valor=""):
        chave = int(valor) if valor.isdecimal() else valor
        if nome == "aba":
            if valor == TIERS and self.aba != TIERS:
                self._aba_antes = self.aba
            self.aba, self.regiao_vista = valor, None
        elif nome == "lutador":
            self.lado, pos = valor.split(":")
            self.pos, self.buscando = int(pos), False
            self._sair_dos_tiers()
            if self.lado != "busca":
                self.pilha = []
        elif nome == "grupo":
            self.grupo, self.tudo = valor, False
        elif nome == "tudo":
            self.tudo = True
        elif nome == "tier":
            self.tier = valor
        elif nome == "filtro":
            self.filtro = valor
        elif nome == "voltar" and self.pilha:
            self.lado, self.pos, self.consulta, self.aba, self.grupo, self.tudo = self.pilha.pop()
            self.volta = True
        elif nome == "regiao":
            self.regiao_vista = valor
        elif nome == "busca":
            self.buscando, self.termo, self.nomear, self.filtro = valor != "0", "", None, "tudo"
        elif nome == "nomear":
            self.buscando, self.termo, self.nomear = True, "", valor
        elif nome == "termo":
            self.termo = valor
        elif nome == "tentar":
            self.erros.pop(chave, None)
            self._pedir(chave)
        elif nome == "abrir":
            lado, _ = self._atual()
            if not self.nomear and (self.aba == TIERS or lado and not (lado == "busca" and self.consulta == chave)):
                self.pilha = self.pilha[-30:] + [(self.lado, self.pos, self.consulta, self.aba, self.grupo, self.tudo)]
            self.buscando = False
            if self.nomear:
                self.prefs["apelidos"][chave_apelido(self.nomear)] = chave
                self._salvar()
                b = self.batalha
                b.adversarios, b.meus = b._resolve(b.adversarios), b._resolve(b.meus)
                self.nomear = None
            else:
                self.consulta, self.lado, self.pos, self.grupo, self.tudo = chave, "busca", 0, None, False
                if self.aba == TIERS:
                    self.aba = "Resumo"
            if isinstance(chave, int) or chave.startswith("local:"):
                self._pedir(chave)
        elif nome == "golpe":
            achou = self.guia.golpe_por_nome(valor)
            if achou:
                return self.acao("abrir", achou)
        return self.tela()

    # ------------------------------------------------------------ painel
    def _sair_dos_tiers(self):
        if self.aba == TIERS:
            self.aba = self._aba_antes

    def _grupos(self, lado):
        return Batalha.grupos(self.batalha.adversarios if lado == "adv" else self.batalha.meus)

    def _atual(self):
        guia = isinstance(self.consulta, str)
        so = lambda: ("busca", {"id": None if guia else self.consulta, "guia": self.consulta if guia else None, "raw": "",
                                "niveis": [], "sexo": "", "qtd": 1})
        if self.lado == "busca" and self.consulta:
            return so()
        for lado in dict.fromkeys([self.lado, "adv", "meu"]):
            gs = self._grupos(lado) if lado != "busca" else []
            if gs:
                return lado, gs[min(self.pos, len(gs) - 1) if lado == self.lado else 0]
        return so() if self.consulta else (None, None)

    def _outro(self, lado):
        if lado == "busca":
            return None
        return next((g for g in self._grupos("meu" if lado == "adv" else "adv") if g["id"]), None)

    def _ficha(self, pid):
        return self.db.cached(pid) or self.db.by_id[pid]

    def tela(self):
        lado, g = self._atual()
        tem, tiers = bool(g and g["id"]), self.aba == TIERS and not self.buscando
        if tiers:
            lado = g = None
        topo = []
        for l, titulo in (("adv", "Inimigo"), ("meu", "Seu")):
            for i, x in enumerate(self._grupos(l)):
                n = x["niveis"]
                det = "" if not n else f"Nv. {n[0]}" if len(set(n)) == 1 else f"Nv. {min(n)}–{max(n)}"
                topo.append({"titulo": f"{titulo} ×{x['qtd']}" if x["qtd"] > 1 else titulo, "det": det, "lado": l,
                             "nome": self.db.by_id[x["id"]]["name"] if x["id"] else x["raw"] or "?",
                             "img": self._sprite(x["id"]) if x["id"] else "", "acao": f"{l}:{i}",
                             "on": lado == l and g is not None and (x["id"], x["raw"]) == (g["id"], g["raw"])})
        if self.consulta:
            topo.append({"titulo": self.guia.rotulo(self.consulta), "det": "", "lado": "busca",
                         "nome": self.guia.nome(self.consulta),
                         "img": self._sprite(self.consulta) if isinstance(self.consulta, int) else "", "acao": "busca:0", "on": lado == "busca"})
        self.v = []
        if lado == "busca" and self.pilha and not self.buscando:
            self.v.append({"t": "voltar", "x": "‹ Voltar", "a": "voltar", "v": "1"})
        if self.buscando:
            self._busca()
        elif tiers:             # um tier de cada vez: são muitos desenhos para o celular baixar e montar juntos
            for b in self.guia.tier_list(self.tier, com_todos=False):
                self.v.append({**b, "v": [[*x, self._sprite(int(x[0]))] for x in b["v"]]} if b["t"] == "grade" else b)
        elif not g:
            self._vazio()
        elif g.get("guia"):
            alvo = next((x for x in self._grupos("adv") if x["id"]), None)
            for b in self.guia.pagina(g["guia"], alvo and (self.db.by_id[alvo["id"]]["name"], self._ficha(alvo["id"])["types"]),
                                      self.grupo, self.tudo, self.regiao.atual, g["guia"] in self.erros):
                if b["t"] == "espera":
                    self._espera(b["v"])
                else:
                    self.v.append(self._pronto(b))
        elif not g["id"]:
            self._h(f"“{g['raw']}” é qual Pokémon?")
            self._p("Parece um apelido. Escolha a espécie uma vez e eu lembro nas próximas batalhas.", "fraco")
            self.v.append({"t": "botao", "x": "Escolher espécie", "a": "nomear", "v": g["raw"]})
        else:
            [self._resumo, self._golpes, self._evolucao, self._locais, self._dados][ABAS.index(self.aba)](
                lado, g, self.db.cached(g["id"]))
        volta, self.volta = self.volta, False
        return json.dumps({"topo": topo, "volta": volta, "nomear": bool(self.nomear), "abas": [] if self.buscando else ABAS if tem else ["Resumo", TIERS],
                           "aba": self.aba if tem or tiers else "Resumo",
                           "buscando": self.buscando, "digitou": bool(self.termo), "corpo": self.v,
                           "chave": [self.buscando, self.aba, self.tier if tiers else self.grupo, g and (g["id"] or g.get("guia") or g["raw"]), lado,
                                     (self.termo, self.filtro) if self.buscando else None]}, ensure_ascii=False)

    def _h(self, x): self.v.append({"t": "h", "x": x})
    def _p(self, x, c=""): self.v.append({"t": "p", "x": x, "c": c})

    @staticmethod
    def _tipos(l):
        return [[t, texto.TIPO.get(t, t), m] for t, m in l]

    def _pronto(self, b):
        """Bloco do guia com os tipos traduzidos, como o HTML espera."""
        if b["t"] == "golpes":
            return self._tabela(b["v"])
        b = dict(b)
        k = "v" if b["t"] == "tipos" else "tipos"
        if k in b:
            b[k] = self._tipos(t if isinstance(t, (tuple, list)) else (t, "") for t in b[k])
        return b

    @staticmethod
    def _tabela(linhas, contra=None, proprios=()):
        out = []
        for r in linhas:
            m = effectiveness(r[2], contra) if contra and r[3] != "status" and r[2] in CHART else None
            out.append([r[0], r[1], r[2], texto.TIPO.get(r[2], r[2]), texto.CATEGORIA.get(r[3], ""), r[4], r[5],
                        "" if m is None else texto.vezes(m), "" if m in (None, 1) else "bom" if m > 1 else "ruim",
                        r[2] in proprios and r[3] != "status"])
        return {"t": "golpes", "v": out, "contra": bool(contra)}

    def _espera(self, pid):
        if pid in self.erros:
            self._p("Não consegui falar com o Pokémon DB. Confira a internet.", "ruim")
            self.v.append({"t": "botao", "x": "Tentar de novo", "a": "tentar", "v": str(pid)})
        else:
            self._pedir(pid)
            self._p("Buscando no Pokémon DB…", "fraco")

    def _vazio(self):
        self._h("Nenhuma batalha na tela")
        self._p("Quando uma batalha começar, o adversário e o seu Pokémon aparecem aqui sozinhos.", "fraco")
        nome, jogos = texto.REGIOES[self.regiao.atual]
        self.v.append({"t": "linha", "n": "Jogo", "x": f"{nome} ({' e '.join(jogos)})"})
        if self.regiao.local:
            self.v.append({"t": "linha", "n": "Local", "x": self.regiao.local})
        self.v.append({"t": "botao", "x": "Buscar Pokémon, golpes, itens…", "a": "busca", "v": "1"})

    def _busca(self):
        if self.nomear:
            self._p(f"Qual é a espécie de “{self.nomear}”?", "fraco")
            res = self.guia.buscar(self.termo, "pokemon", limite=30) if self.termo.strip() else []
        else:
            self.v.append({"t": "opcoes", "a": "filtro", "v": [[k, n, k == self.filtro, False] for k, n in FILTROS]})
            res = self.guia.buscar_ou_tudo(self.termo, self.filtro, self.regiao.atual)
        if self.termo.strip() and not res:
            self._p("Nada com esse nome até a 5ª geração.", "fraco")
        if not self.nomear and not self.termo.strip() and self.filtro == "tudo":
            self._p("Digite o nome em inglês, como aparece no jogo, ou escolha um filtro para ver a lista.", "fraco")
        self.v += [self._pronto(b) for b in res]

    def _resumo(self, lado, g, d):
        pid, f = g["id"], self._ficha(g["id"])
        tipos = f["types"]
        sexo = {"f": "♀ ", "m": "♂ "}.get(g["sexo"], "") if not (d and d["gender"] == "Genderless") else ""
        self.v.append({"t": "cabeca", "img": self._sprite(pid), "num": f"{sexo}Nº {pid}",
                       "tipos": self._tipos((t, "") for t in tipos), "tier": self.guia.tiers.de(pid)})
        for titulo, lista in confrontos(tipos):
            self._h(titulo)
            if lista:
                self.v.append({"t": "tipos", "v": self._tipos((t, texto.vezes(m)) for t, m in lista)})
            else:
                self._p("Nenhum tipo", "fraco")
        outro = self._outro(lado)
        o = self._ficha(outro["id"]) if outro else None
        if outro:
            self._h(f"Contra {'o seu ' if lado == 'adv' else ''}{self.db.by_id[outro['id']]['name']}")
            ataque = lambda de, em: self._tipos((t, texto.vezes(effectiveness(t, em))) for t in de)
            ele, voce = (tipos, o["types"]) if lado == "adv" else (o["types"], tipos)
            self.v.append({"t": "linha", "n": "Você ataca", "tipos": ataque(voce, ele)})
            self.v.append({"t": "linha", "n": "Ele ataca", "tipos": ataque(ele, voce)})
            dele, seu = (f["stats"][5], o["stats"][5]) if lado == "adv" else (o["stats"][5], f["stats"][5])
            frase, cor = (("Você é mais rápido", "bom") if seu > dele else ("Ele é mais rápido", "ruim")
                          if dele > seu else ("Empate", ""))
            self.v.append({"t": "linha", "n": "Velocidade", "x": f"{frase} ({seu} × {dele})", "c": cor})
        self._h("Habilidades")
        if d:
            for a in d["abilities"]:
                chave, nome = self.guia.habilidade_por_nome(a["name"]), a["name"] + (" (oculta)" if a["hidden"] else "")
                self.v.append({"t": "elo", "x": nome, "a": "abrir", "v": chave} if chave else
                              {"t": "p", "x": nome, "c": "forte"})
                if a["desc"]:
                    self._p(a["desc"], "fraco")
        else:
            self._espera(pid)
        self._h("Status base")
        if outro:
            self._p(f"Traço branco: {self.db.by_id[outro['id']]['name']}", "nota")
        self.v.append({"t": "barras", "n": texto.STATUS, "v": f["stats"], "o": o["stats"] if o else None})
        self._p(self.guia.tiers.de(pid)["fonte"], "nota")

    def _golpes(self, lado, g, d):
        if not d or d["moves"] is None:
            return self._espera(g["id"])
        grupos = [k for k in texto.GRUPO if k in d["moves"]] + [k for k in d["moves"] if k not in texto.GRUPO]
        if not grupos:
            return self._p("O Pokémon DB não lista golpes da Gen 5 para ele.", "fraco")
        outro = self._outro(lado)
        contra = self._ficha(outro["id"])["types"] if outro else None
        proprios = self._ficha(g["id"])["types"]
        atual = self.grupo if self.grupo in grupos else grupos[0]
        self.v.append({"t": "opcoes", "a": "grupo", "v": [[k, texto.GRUPO.get(k, k), k == atual, False] for k in grupos]})

        tabela = lambda linhas: self.v.append(self._tabela(linhas, contra, proprios))
        linhas = d["moves"][atual]
        if atual == "Moves learnt by level up" and g["niveis"]:
            nivel, sabe = max(g["niveis"]), []
            for r in linhas:
                if r[0].isdigit() and int(r[0]) <= nivel:
                    sabe = [x for x in sabe if x[1] != r[1]] + [r]
            if sabe:
                self._h(f"Prováveis no nível {nivel}")
                tabela(sabe[-4:][::-1])
                self._h("Todos por nível")
        tabela(linhas)
        self._p("Lista de Black 2 e White 2. Alguns golpes podem ser diferentes no PokeMMO.", "nota")

    def _evolucao(self, lado, g, d):
        if not d:
            return self._espera(g["id"])
        if not d["evolution"]:
            return self._p("Não evolui e não vem de nenhum outro.", "fraco")
        self._p("Toque em um Pokémon para abrir a ficha dele.", "nota")
        vistos = set()
        for de, cond, para in d["evolution"]:
            vindo = f", vindo de {de[1]}" if len(d["evolution"]) > 1 else ""
            for (_, nome, pid), det in ((de, "Forma inicial da linha"), (para, texto.evolucao(cond) + vindo)):
                if det.startswith("Forma") and pid in vistos:
                    continue
                vistos.add(pid)
                self.v.append({"t": "item", "x": nome, "det": det, "img": self._sprite(pid), "a": "abrir", "v": str(pid)})

    def _locais(self, lado, g, d):
        if not d:
            return self._espera(g["id"])
        vista = self.regiao_vista or self.regiao.atual
        self.v.append({"t": "opcoes", "a": "regiao", "v": [[r, n, r == vista, r == self.regiao.atual]
                                                          for r, (n, _) in texto.REGIOES.items()]})
        achou = False
        for jogos, onde in d["locations"]:
            meus = [j for j in jogos if j in texto.REGIOES[vista][1]]
            if meus:
                achou = True
                self._h(" e ".join(meus))
                self._p(texto.local(onde))
        if not achou:
            self._p("O Pokémon DB não tem locais dele neste jogo.", "fraco")
        self._p("Locais do jogo original. O PokeMMO muda alguns encontros.", "nota")

    def _dados(self, lado, g, d):
        if not d:
            return self._espera(g["id"])
        for k, nome in (("ev", "Dá de EV"), ("catch", "Captura"), ("exp", "Exp. base"), ("growth", "Crescimento"),
                        ("friendship", "Amizade"), ("gender", "Gênero"), ("eggs", "Grupo de ovo"),
                        ("cycles", "Ciclos de ovo"), ("height", "Altura"), ("weight", "Peso")):
            self.v.append({"t": "linha", "n": nome, "x": texto.valor(k, d[k])})
        jogos = texto.REGIOES[self.regiao.atual][1]
        for quais, t in d["dex"]:
            if set(quais) & set(jogos):
                self._h(f"Pokédex de {' e '.join(j for j in quais if j in jogos)}")
                self._p(t)
                break


def provar(motor, arquivo):
    """Para os testes no aparelho: o que se lê de uma imagem, com o leitor de texto de verdade."""
    a = np.asarray(Image.open(arquivo).convert("RGB"))
    t = time.monotonic()
    adv, meus = motor.reader.battle(a, android.linhas)
    ms = round((time.monotonic() - t) * 1000)
    linhas = android.linhas(a)
    nome = lambda r: f"{motor.db.by_id[r['id']]['name'] if r['id'] else '?' + r['raw']} {r['level']}{r['gender']}"
    por_texto = motor.reader.battle_lines(a, linhas)
    regs, local = motor.reader.region_lines(linhas, a.shape[0])
    return json.dumps({"adv": sorted(map(nome, adv)), "meu": sorted(map(nome, meus)), "ms": ms, "local": local,
                       "texto": [sorted(map(nome, l)) for l in por_texto], "regioes": sorted(regs)}, ensure_ascii=False)


def criar(ponte):
    CACHE.mkdir(parents=True, exist_ok=True)
    from logging.handlers import RotatingFileHandler
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", force=True,
                        handlers=[RotatingFileHandler(CACHE / "log.txt", maxBytes=200_000, encoding="utf8")])
    return Motor(ponte)
