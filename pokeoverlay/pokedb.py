"""Dados do Pokémon DB (pokemondb.net): índice embutido, páginas sob demanda e cache em disco.

O PokeMMO usa a tabela de tipos da Gen 5 (sem Fada; Aço resiste a Fantasma/Sombrio), então
tipos, status e habilidades são corrigidos para a Gen 5 com a seção "changes" de cada página.
"""
import http.client, json, os, re, ssl, sys, threading, time, urllib.error, urllib.request
from pathlib import Path

from bs4 import BeautifulSoup

BASE = "https://pokemondb.net"
SPRITE = "https://img.pokemondb.net/sprites/black-white/normal/%s.png"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PokeOverlay/1.0"
CRAWL_DELAY = 2.0          # pedido pelo robots.txt do site
CACHE_VERSION = 2
CACHE = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "PokeOverlay"
SEED = Path(__file__).parent / "seed"

TYPES = ["Normal", "Fire", "Water", "Electric", "Grass", "Ice", "Fighting", "Poison", "Ground",
         "Flying", "Psychic", "Bug", "Rock", "Ghost", "Dragon", "Dark", "Steel"]
# Atacante -> {defensor: multiplicador}, Gen 2 a 5.
CHART = {
    "Normal": {"Rock": .5, "Ghost": 0, "Steel": .5},
    "Fire": {"Fire": .5, "Water": .5, "Grass": 2, "Ice": 2, "Bug": 2, "Rock": .5, "Dragon": .5, "Steel": 2},
    "Water": {"Fire": 2, "Water": .5, "Grass": .5, "Ground": 2, "Rock": 2, "Dragon": .5},
    "Electric": {"Water": 2, "Electric": .5, "Grass": .5, "Ground": 0, "Flying": 2, "Dragon": .5},
    "Grass": {"Fire": .5, "Water": 2, "Grass": .5, "Poison": .5, "Ground": 2, "Flying": .5, "Bug": .5,
              "Rock": 2, "Dragon": .5, "Steel": .5},
    "Ice": {"Fire": .5, "Water": .5, "Grass": 2, "Ice": .5, "Ground": 2, "Flying": 2, "Dragon": 2, "Steel": .5},
    "Fighting": {"Normal": 2, "Ice": 2, "Poison": .5, "Flying": .5, "Psychic": .5, "Bug": .5, "Rock": 2,
                 "Ghost": 0, "Dark": 2, "Steel": 2},
    "Poison": {"Grass": 2, "Poison": .5, "Ground": .5, "Rock": .5, "Ghost": .5, "Steel": 0},
    "Ground": {"Fire": 2, "Electric": 2, "Grass": .5, "Poison": 2, "Flying": 0, "Bug": .5, "Rock": 2, "Steel": 2},
    "Flying": {"Electric": .5, "Grass": 2, "Fighting": 2, "Bug": 2, "Rock": .5, "Steel": .5},
    "Psychic": {"Fighting": 2, "Poison": 2, "Psychic": .5, "Dark": 0, "Steel": .5},
    "Bug": {"Fire": .5, "Grass": 2, "Fighting": .5, "Poison": .5, "Flying": .5, "Psychic": 2, "Ghost": .5,
            "Dark": 2, "Steel": .5},
    "Rock": {"Fire": 2, "Ice": 2, "Fighting": .5, "Ground": .5, "Flying": 2, "Bug": 2, "Steel": .5},
    "Ghost": {"Normal": 0, "Psychic": 2, "Ghost": 2, "Dark": .5, "Steel": .5},
    "Dragon": {"Dragon": 2, "Steel": .5},
    "Dark": {"Fighting": .5, "Psychic": 2, "Ghost": 2, "Dark": .5, "Steel": .5},
    "Steel": {"Fire": .5, "Water": .5, "Electric": .5, "Ice": 2, "Rock": 2, "Steel": .5},
}
STATS = ["HP", "Attack", "Defense", "Sp. Atk", "Sp. Def", "Speed"]


def effectiveness(attack, defenders):
    m = 1.0
    for d in defenders:
        m *= CHART[attack].get(d, 1)
    return m


def confrontos(tipos):
    """[(título, [(tipo, multiplicador), ...])] de um Pokémon: o que ele bate bem ou mal e o que bate bem ou mal nele.

    No ataque vale o melhor dos tipos dele contra cada tipo sozinho, como nos golpes que ganham bônus por serem do tipo dele.
    """
    ataque = {t: max(effectiveness(meu, [t]) for meu in tipos) for t in TYPES}
    defesa = {t: effectiveness(t, tipos) for t in TYPES}
    forte = lambda d: sorted(((t, m) for t, m in d.items() if m > 1), key=lambda x: -x[1])
    fraco = lambda d: sorted(((t, m) for t, m in d.items() if m < 1), key=lambda x: x[1])
    return [("Efetivo contra", forte(ataque)), ("Inefetivo contra", fraco(ataque)),
            ("Counterado por", forte(defesa)), ("Resiste a", fraco(defesa))]


def gen5_types(types):
    """Fada não existe na Gen 5: era Normal quando vem primeiro e inexistente quando vem depois."""
    out = ["Normal" if t == "Fairy" and i == 0 else t for i, t in enumerate(types)]
    return [t for t in out if t != "Fairy"]


def _txt(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def _tight(el):
    return re.sub(r"\s+([,.)])", r"\1", _txt(el)).replace("( ", "(")


# ---------------------------------------------------------------- parsers
def parse_index(html):
    out = {}
    for tr in BeautifulSoup(html, "lxml").select("table#pokedex tbody tr"):
        num = int(tr.select_one("td.cell-num")["data-sort-value"])
        if num > 649 or num in out:      # PokeMMO vai até Unova; a 1ª linha é a forma base
            continue
        a = tr.select_one("a.ent-name")
        nums = [int(td.get_text()) for td in tr.select("td.cell-num")[1:]]
        out[num] = {"id": num, "name": a.get_text(), "slug": a["href"].rsplit("/", 1)[1],
                    "types": gen5_types([t.get_text() for t in tr.select("a.type-icon")]),
                    "stats": nums[1:7]}
    return [out[k] for k in sorted(out)]


def parse_locations(html):
    regions = {r: {} for r in ("kanto", "johto", "hoenn", "sinnoh", "unova")}
    for region, name in re.findall(r'href="/location/([a-z]+)-[^"]+"[^>]*>([^<]+)<', html):
        if region in regions:
            regions[region][name.replace("&#039;", "'").replace("&eacute;", "é").replace("&amp;", "&")] = 1
    return {r: list(v) for r, v in regions.items()}


def _applies_gen5(prefix):
    m = re.match(r"In Generations? (\d)(?:-(\d))?", prefix)
    return bool(m) and int(m.group(1)) <= 5 <= int(m.group(2) or m.group(1))


def parse_main(html, entry):
    s = BeautifulSoup(html, "lxml")
    panel = s.select_one(".tabset-basics .sv-tabs-panel") or s
    d = {"types": entry["types"], "stats": list(entry["stats"])}
    rows = {}
    for tr in panel.select("table.vitals-table tr"):
        th, td = tr.find("th"), tr.find("td")
        if th and td:
            rows.setdefault(_txt(th), td)
    for key, label in (("species", "Species"), ("height", "Height"), ("weight", "Weight"), ("ev", "EV yield"),
                       ("catch", "Catch rate"), ("friendship", "Base Friendship"), ("exp", "Base Exp."),
                       ("growth", "Growth Rate"), ("eggs", "Egg Groups"), ("gender", "Gender"),
                       ("cycles", "Egg cycles")):
        d[key] = _tight(rows.get(label))
    d["abilities"] = []
    if "Abilities" in rows:
        for a in rows["Abilities"].select("a"):
            hidden = a.parent.name == "small" and "hidden" in a.parent.get_text()
            d["abilities"].append({"name": a.get_text(), "desc": a.get("title", ""), "hidden": hidden})

    d["changes"] = []
    h = s.find("h2", string=re.compile(r" changes$"))
    ul = h.find_next("ul") if h else None
    for li in ul.find_all("li") if ul else []:
        t = _tight(li)
        if not _applies_gen5(t):
            continue
        d["changes"].append(t)
        if m := re.search(r"has a base ([A-Z][\w. ]+?) of (\d+)", t):
            name = {"Special Attack": "Sp. Atk", "Special Defense": "Sp. Def"}.get(m[1], m[1])
            if name in STATS:
                d["stats"][STATS.index(name)] = int(m[2])
        if m := re.search(r"has a base experience yield of (\d+)", t):
            d["exp"] = m[1]
        if m := re.search(r"has a base Friendship value of (\d+)", t):
            d["friendship"] = m[1]
        if m := re.search(r"does not have the (.+?) ability", t):
            d["abilities"] = [a for a in d["abilities"] if a["name"] != m[1]]
        elif m := re.search(r"has the (.+?) ability", t):
            if all(a["name"] != m[1] for a in d["abilities"]):
                normal = [a for a in d["abilities"] if not a["hidden"]]
                if len(normal) == 1:     # habilidade única trocada (ex.: Gengar, Levitate)
                    d["abilities"].remove(normal[0])
                d["abilities"].insert(0, {"name": m[1], "desc": "", "hidden": False})

    d["evolution"] = _parse_evolution(s)
    d["dex"] = _parse_game_rows(s, "dex-flavor")
    d["locations"] = _parse_game_rows(s, "dex-locations")
    return d


def _parse_evolution(s):
    """Lista de [de, condição, para]; os slugs permitem clicar na evolução."""
    links, seen = [], set()

    def card(el):
        a = el.select_one("a.ent-name")
        num = int(re.sub(r"\D", "", el.select_one("small").get_text()) or 0)
        return (a["href"].rsplit("/", 1)[1], a.get_text(), num) if a else None

    def walk(box, prev):
        cond = ""
        for el in box.find_all(True, recursive=False):
            cls = el.get("class", [])
            if "infocard-arrow" in cls:
                cond = _tight(el).strip("()")
            elif "infocard-evo-split" in cls:
                for sub in el.select(":scope > .infocard-list-evo"):
                    walk(sub, prev)
            elif "infocard-list-evo" in cls:
                walk(el, prev)
            elif "infocard" in cls:
                cur = card(el)
                if cur and prev and cur[2] <= 649 and prev[2] <= 649:
                    k = (prev[0], cur[0], cond)
                    if k not in seen:
                        seen.add(k)
                        links.append([list(prev), cond, list(cur)])
                prev = cur or prev
    for box in s.select("div.infocard-list-evo"):
        if not box.find_parent(class_="infocard-list-evo"):
            walk(box, None)
    # A Shedinja surge junto com a Ninjask, mas vem da Nincada; o site desenha as duas em sequência.
    fixed = []
    for src, cond, dst in links:
        if dst[0] == "ninjask" and "empty spot" in cond:
            continue
        fixed.append([["nincada", "Nincada", 290] if dst[0] == "shedinja" else src, cond, dst])
    return fixed


def _parse_game_rows(s, anchor):
    a = s.find(id=anchor)
    t = a.find_next("table") if a else None
    out = []
    for tr in t.select("tr") if t else []:
        games = [g.get_text() for g in tr.select("th .igame")]
        if games and tr.find("td"):
            out.append([games, _tight(tr.find("td"))])
    return out


def parse_moves(html):
    s = BeautifulSoup(html, "lxml")
    panels = s.select(".tabset-moves-game > .sv-tabs-panel-list > .sv-tabs-panel")
    root = panels[-1] if panels else s      # última aba = Black 2/White 2
    out = {}
    for h in root.find_all("h3"):
        title, rows, el = _txt(h), [], h
        while (el := el.find_next_sibling()) is not None and el.name != "h3":
            table = el if el.name == "table" else el.select_one("table.data-table")
            if not table:
                continue
            heads = [_txt(th) for th in table.select("thead th")]
            for tr in table.select("tbody tr"):
                c = tr.find_all("td")
                if len(c) != len(heads):
                    continue
                r = dict(zip(heads, c))
                num = lambda k: (_txt(r[k]) if k in r else "").replace("—", "–") or "–"
                cat = r["Cat."].get("data-sort-value", "") if "Cat." in r else ""
                rows.append([_txt(c[0]) if heads[0] != "Move" else "", _txt(r["Move"]), _txt(r["Type"]), cat,
                             num("Power"), num("Acc.")])
            break
        if rows and title not in out:
            out[title] = rows
    return out


JOGOS_LOCAL = {"kanto": ("FR", "LG"), "johto": ("HG", "SS"), "hoenn": ("E",), "sinnoh": ("Pt",),
               "unova": ("B", "W", "B2", "W2")}


def parse_encontros(html, regiao, por_slug):
    """[[área, método, número, níveis, frequência]] do local, só nos jogos que o PokeMMO usa para a região."""
    from .texto import CHANCE
    out = {}
    for t in BeautifulSoup(html, "lxml").select("table.data-table"):
        h2, h3 = t.find_previous("h2"), t.find_previous("h3")
        area = _txt(h2).partition(" - ")[2].replace("Main", "")
        for tr in t.select("tbody tr"):
            a = tr.select_one("a.ent-name")
            jogos = [td.get_text(strip=True) for td in tr.select("td.cell-loc-game")
                     if "cell-loc-game-blank" not in td["class"]]
            p = a and por_slug.get(a["href"].rsplit("/", 1)[1])
            if not p or not set(jogos) & set(JOGOS_LOCAL[regiao]):
                continue
            nivel = [int(n) for n in re.findall(r"\d+", _txt(tr.select_one("td.cell-num")))]
            vezes = [CHANCE[i["title"]] for i in tr.select("img[title]") if i["title"] in CHANCE]
            r = out.setdefault((area, _txt(h3), p["id"]), [[], ""])     # o site repete por nível e por hora do dia
            r[0] += nivel
            r[1] = r[1] or (vezes[0] if vezes else "")
    faixa = lambda n: "?" if not n else str(n[0]) if min(n) == max(n) else f"{min(n)} a {max(n)}"
    return [[*k, faixa(n), f] for k, (n, f) in out.items()]


# ---------------------------------------------------------------- acesso
def contexto_ssl():
    """Os certificados do sistema mais os que vêm no programa.

    O Python empacotado só procura os do sistema na pasta do Ubuntu em que foi montado. Em outras distribuições
    (NixOS, por exemplo) ele não acharia nenhum e recusaria todos os sites. SSL_CERT_FILE e SSL_CERT_DIR valem.
    """
    c = ssl.create_default_context()
    try:
        import certifi
        c.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return c


def motivo(e):
    """(explicação para o jogador, se o que falhou foi a conexão) de um erro ao baixar."""
    if isinstance(e, urllib.error.HTTPError):
        return f"O Pokémon DB respondeu com o erro {e.code}.", False
    if isinstance(getattr(e, "reason", e), ssl.SSLCertVerificationError):
        return "Conexão segura recusada. Confira a data e a hora do computador.", True
    if isinstance(e, (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError, ssl.SSLError)):
        return "Sem conexão com o Pokémon DB. Confira a internet.", True
    return "Não consegui ler os dados do Pokémon DB.", False


class PokeDB:
    def __init__(self):
        self.index = json.loads((SEED / "index.json").read_text("utf8"))
        self.locations = json.loads((SEED / "locations.json").read_text("utf8"))
        self.by_id = {p["id"]: p for p in self.index}
        self.by_slug = {p["slug"]: p for p in self.index}
        # O site pede 2 s entre páginas; os desenhos ficam em outro servidor, de arquivos estáticos.
        self._filas = {"site": (threading.Lock(), CRAWL_DELAY), "img": (threading.Lock(), .25)}
        self._ultimo = {}
        self._ssl = contexto_ssl()
        self._mem = {}
        (CACHE / "pokemon").mkdir(parents=True, exist_ok=True)
        (CACHE / "locais").mkdir(parents=True, exist_ok=True)
        (CACHE / "sprites").mkdir(parents=True, exist_ok=True)

    def _get(self, url, fila="site"):
        lock, espera = self._filas[fila]
        with lock:
            falta = self._ultimo.get(fila, 0) + espera - time.monotonic()
            if falta > 0:
                time.sleep(falta)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=20, context=self._ssl) as r:
                    return r.read()
            finally:
                self._ultimo[fila] = time.monotonic()

    @staticmethod
    def _write(path, data):
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)

    def cached(self, pid):
        if pid in self._mem:
            return self._mem[pid]
        f = self._arquivo(pid)
        try:
            d = json.loads(f.read_text("utf8"))
            if d.get("v") == CACHE_VERSION:
                self._mem[pid] = d
                return d
        except (OSError, ValueError):
            pass
        return None

    @staticmethod
    def _arquivo(pid):
        if isinstance(pid, str):        # "local:hoenn-route-110"
            return CACHE / "locais" / f"{pid.partition(':')[2]}.json"
        return CACHE / "pokemon" / f"{pid}.json"

    def completo(self, pid):
        d = self.cached(pid)
        return bool(d) and d.get("moves", True) is not None

    def fetch(self, pid, partial=None):
        """Baixa (ou lê do cache) tudo do Pokémon. Bloqueante: chamar fora da thread da interface.

        `partial()` é chamada quando a ficha já dá para mostrar e só faltam os golpes ("moves" ainda None).
        """
        d = self.cached(pid)
        if self.completo(pid):
            return d
        if isinstance(pid, str):
            slug = pid.partition(":")[2]
            html = self._get(f"{BASE}/location/{slug}").decode("utf8")
            d = {"v": CACHE_VERSION, "encontros": parse_encontros(html, slug.split("-")[0], self.by_slug)}
            self._write(self._arquivo(pid), json.dumps(d, ensure_ascii=False).encode("utf8"))
            self._mem[pid] = d
            return d
        e = self.by_id[pid]
        if not d:
            d = parse_main(self._get(f"{BASE}/pokedex/{e['slug']}").decode("utf8"), e)
            d["moves"] = None
            self._mem[pid] = d
            if partial:
                partial()
        moves = parse_moves(self._get(f"{BASE}/pokedex/{e['slug']}/moves/5").decode("utf8"))
        d = {**d, "moves": moves, "v": CACHE_VERSION}
        self._write(self._arquivo(pid), json.dumps(d, ensure_ascii=False).encode("utf8"))
        self._mem[pid] = d
        return d

    def sprite_path(self, pid):
        return CACHE / "sprites" / f"{pid}.png"

    def fetch_sprite(self, pid):
        f = self.sprite_path(pid)
        if not f.exists():
            self._write(f, self._get(SPRITE % self.by_id[pid]["slug"], "img"))
        return f


if __name__ == "__main__":      # gera os arquivos de seed: python pokedb.py all.html location.html
    SEED.mkdir(exist_ok=True)
    idx = parse_index(Path(sys.argv[1]).read_text("utf8"))
    (SEED / "index.json").write_text(json.dumps(idx, ensure_ascii=False), "utf8")
    loc = parse_locations(Path(sys.argv[2]).read_text("utf8"))
    (SEED / "locations.json").write_text(json.dumps(loc, ensure_ascii=False), "utf8")
    print(len(idx), {k: len(v) for k, v in loc.items()})
