"""Estado da batalha ao longo do tempo: segura os últimos Pokémon enquanto as placas somem nas animações."""
import re
import time

FIM_DE_BATALHA = 12.0      # segundos sem nenhuma placa até considerar que acabou


def chave_apelido(nome):
    return re.sub(r"\W", "", nome.lower())


class Batalha:
    def __init__(self, apelidos=None):
        self.apelidos = apelidos if apelidos is not None else {}
        self.adversarios, self.meus = [], []
        self.ativa = False
        self._vista = 0.0
        self._suspeita = {}

    def _resolve(self, lidos):
        out = []
        for r in lidos:
            r = dict(r)
            # O apelido escolhido pelo jogador vale mais do que a semelhança com um nome de espécie.
            r["id"] = self.apelidos.get(chave_apelido(r["raw"])) or r["id"]
            out.append(r)
        return out

    def _troca(self, lado, atual, novo):
        """Aceita na hora o que foi reconhecido; uma leitura ruim só substitui outra boa se se repetir."""
        if not novo:
            return atual
        if atual and all(r["id"] for r in atual) and not all(r["id"] for r in novo):
            marca = tuple(chave_apelido(r["raw"]) for r in novo)
            if self._suspeita.get(lado) != marca:
                self._suspeita[lado] = marca
                return atual
        self._suspeita.pop(lado, None)
        for n in novo:       # nível ou sexo que não deu para ler agora continua valendo o anterior
            for a in atual:
                if a["id"] and a["id"] == n["id"] and abs(a["x"] - n["x"]) < 40 and abs(a["y"] - n["y"]) < 20:
                    n["level"] = n["level"] or a["level"]
                    n["gender"] = n["gender"] or a["gender"]
        return novo

    def atualizar(self, adversarios, meus, agora=None):
        """Devolve True quando uma batalha nova começa."""
        agora = time.monotonic() if agora is None else agora
        if not adversarios and not meus:
            if self.ativa and agora - self._vista > FIM_DE_BATALHA:
                self.ativa = False
            return False
        nova = not self.ativa
        if nova:
            self.adversarios, self.meus = [], []
            self._suspeita.clear()
        self.ativa, self._vista = True, agora
        self.adversarios = self._troca("adv", self.adversarios, self._resolve(adversarios))
        self.meus = self._troca("meu", self.meus, self._resolve(meus))
        return nova

    @staticmethod
    def grupos(lado):
        """Junta repetidos da mesma espécie (hordas): [{id, raw, niveis, sexo, qtd}]."""
        out = []
        for r in lado:
            for g in out:
                if (g["id"], g["id"] or chave_apelido(g["raw"])) == (r["id"], r["id"] or chave_apelido(r["raw"])):
                    g["qtd"] += 1
                    if r["level"]:
                        g["niveis"].append(r["level"])
                    if g["sexo"] != r["gender"]:
                        g["sexo"] = ""
                    break
            else:
                out.append({"id": r["id"], "raw": r["raw"], "qtd": 1, "sexo": r["gender"],
                            "niveis": [r["level"]] if r["level"] else []})
        return out


class Regiao:
    """Região atual. Só troca depois de duas leituras iguais e, em nomes ambíguos, mantém a que já estava."""

    def __init__(self, inicial="hoenn"):
        self.atual, self.local, self._cand = inicial, "", None

    def atualizar(self, candidatas, local):
        if not candidatas:
            return False
        antes = (self.atual, self.local)
        if self.atual in candidatas:
            self.local, self._cand = local, None
        else:
            nova = next(r for r in ("kanto", "johto", "hoenn", "sinnoh", "unova") if r in candidatas)
            if self._cand == nova:
                self.atual, self.local, self._cand = nova, local, None
            else:
                self._cand = nova
        return antes != (self.atual, self.local)
