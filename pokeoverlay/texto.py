"""Textos em português para os dados do Pokémon DB."""
import re

TIPO = {"Normal": "Normal", "Fire": "Fogo", "Water": "Água", "Electric": "Elétrico", "Grass": "Planta", "Ice": "Gelo",
        "Fighting": "Lutador", "Poison": "Veneno", "Ground": "Terra", "Flying": "Voador", "Psychic": "Psíquico",
        "Bug": "Inseto", "Rock": "Pedra", "Ghost": "Fantasma", "Dragon": "Dragão", "Dark": "Sombrio", "Steel": "Aço",
        "Fairy": "Fada"}
STATUS = ["HP", "Ataque", "Defesa", "Atq. Esp.", "Def. Esp.", "Velocidade"]
CATEGORIA = {"physical": "Fís", "special": "Esp", "status": "Est"}
GRUPO = {"Moves learnt by level up": "Por nível", "Moves learnt by TM": "TM", "Moves learnt by HM": "HM",
         "Move Tutor moves": "Tutor", "Egg moves": "Ovo", "Pre-evolution moves": "Pré-evolução",
         "Transfer-only moves": "Transferência", "Special moves": "Especiais",
         "Moves learnt on evolution": "Ao evoluir"}
METODO = {"Walking": "Andando", "Surfing": "Surfando", "Old Rod": "Old Rod", "Gift": "Presente",
          "Interact": "Falando ou tocando", "Trade": "Troca", "Rock Smash": "Rock Smash", "Event": "Evento"}
CHANCE = {"Common": "comum", "Uncommon": "incomum", "Rare": "raro", "Very Rare": "muito raro", "Limited": "limitado"}
REGIOES = {"kanto": ("Kanto", ["FireRed", "LeafGreen"]),
           "johto": ("Johto", ["HeartGold", "SoulSilver"]),
           "hoenn": ("Hoenn", ["Emerald"]),
           "sinnoh": ("Sinnoh", ["Platinum"]),
           "unova": ("Unova", ["Black", "White"])}

_VALOR = [
    ("growth", {"Medium Fast": "Médio-rápido", "Medium Slow": "Médio-lento", "Fast": "Rápido", "Slow": "Lento",
                "Erratic": "Irregular", "Fluctuating": "Oscilante"}),
    ("eggs", {"Undiscovered": "Não cruza", "Monster": "Monstro", "Human-Like": "Humanoide", "Water 1": "Água 1",
              "Water 2": "Água 2", "Water 3": "Água 3", "Bug": "Inseto", "Flying": "Voador", "Field": "Campo",
              "Fairy": "Fada", "Grass": "Planta", "Mineral": "Mineral", "Amorphous": "Amorfo", "Dragon": "Dragão",
              "Ditto": "Ditto"}),
    ("gender", {"Genderless": "Sem gênero", "female": "fêmea", "male": "macho"}),
    ("ev", {"Sp. Atk": "Atq. Esp.", "Sp. Def": "Def. Esp.", "Attack": "Ataque", "Defense": "Defesa",
            "Speed": "Velocidade"}),
    ("cycles", {"steps": "passos"}),
    ("catch", {"with PokéBall, full HP": "com Poké Bola e HP cheio"}),
    ("friendship", {"lower than normal": "abaixo do normal", "higher than normal": "acima do normal",
                    "normal": "normal"}),
]


def _troca(texto, mapa):
    if not mapa:
        return texto
    padrao = "|".join(re.escape(k) for k in sorted(mapa, key=len, reverse=True))
    return re.sub(rf"(?<!\w)(?:{padrao})(?!\w)", lambda m: mapa[m[0]], texto)


def valor(campo, texto):
    texto = _troca(texto or "", dict(_VALOR).get(campo))
    if campo in ("height", "weight"):      # tira pés e libras
        texto = texto.split(" (")[0]
    texto = re.sub(r"(\d),(\d{3})", r"\1.\2", texto)
    return re.sub(r"(\d)\.(\d+)(%| kg| m)", r"\1,\2\3", texto) or "–"


def evolucao(cond):
    if not cond:
        return "Evolui"
    c = cond
    for a, b in ((r"^Level (\d+)", r"Nível \1"), (r"\blevel up near an? (.+)", r"subir de nível perto de \1"),
                 (r"\blevel up at (.+)", r"subir de nível em \1"), (r"\blevel up", "subir de nível"),
                 (r"^use ", "Usar "), (r"\bTrade holding\b", "Trocar segurando"), (r"\btrade holding\b", "trocar segurando"),
                 (r"^Trade\b", "Trocar"), (r"\bholding\b", "segurando"), (r"\bhigh Friendship\b", "amizade alta"),
                 (r"\bHigh Friendship\b", "Amizade alta"), (r"\bafter (.+) learned\b", r"sabendo \1"),
                 (r"\bDaytime\b", "de dia"), (r"\bNighttime\b", "de noite"), (r"\bFemale\b", "fêmea"),
                 (r"\bMale\b", "macho"), (r"\bfemale\b", "fêmea"), (r"\bmale\b", "macho"),
                 (r"empty spot in party, Pokéball in bag", "com vaga na equipe e Poké Bola na mochila"),
                 (r"\bhigh Beauty\b", "Beleza alta"), (r"Attack > Defense", "Ataque maior que Defesa"),
                 (r"Attack < Defense", "Ataque menor que Defesa"), (r"Attack = Defense", "Ataque igual à Defesa"),
                 (r"\bin rain\b", "na chuva"), (r"\bwith ", "com "), (r"\bor\b", "ou")):
        c = re.sub(a, b, c)
    return c[0].upper() + c[1:]


def local(texto):
    if re.match(r"Trade/migrate from another game", texto):
        return "Não aparece aqui: só por troca ou transferência"
    if re.match(r"Not available in this game", texto):
        return "Não aparece neste jogo"
    texto = re.sub(r"^Evolve ", "Evolua ", texto)
    texto = re.sub(r"^Breed ", "Cruze ", texto)
    return texto


def vezes(m):
    return {0: "0×", .25: "¼×", .5: "½×", 1: "1×", 2: "2×", 4: "4×"}.get(m, f"{m:g}×")
