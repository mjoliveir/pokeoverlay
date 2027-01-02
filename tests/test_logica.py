"""Regras que não dependem de tela nem de internet."""
import ssl
from urllib.error import HTTPError, URLError

from pokeoverlay import texto
from pokeoverlay.batalha import Batalha, Regiao
from pokeoverlay.pokedb import PokeDB, contexto_ssl, effectiveness, gen5_types, motivo


def lido(raw, pid, nivel=10, meu=False, x=300, y=200, sexo="m"):
    return {"raw": raw, "id": pid, "level": nivel, "gender": sexo, "mine": meu, "x": x, "y": y, "scale": 1}


def test_tabela_de_tipos_da_gen5():
    assert effectiveness("Electric", ["Water", "Flying"]) == 4
    assert effectiveness("Ground", ["Flying", "Steel"]) == 0
    assert effectiveness("Ghost", ["Steel"]) == .5
    assert effectiveness("Dark", ["Steel"]) == .5
    assert gen5_types(["Fairy"]) == ["Normal"]
    assert gen5_types(["Fairy", "Flying"]) == ["Normal", "Flying"]
    assert gen5_types(["Water", "Fairy"]) == ["Water"]


def test_indice_vai_ate_unova_e_sem_fada():
    db = PokeDB()
    assert len(db.index) == 649 and db.by_id[649]["name"] == "Genesect"
    assert not [p for p in db.index if "Fairy" in p["types"] or not 1 <= len(p["types"]) <= 2 or len(p["stats"]) != 6]
    assert db.by_id[282]["types"] == ["Psychic"]        # Gardevoir


def test_batalha_segura_o_ultimo_enquanto_a_placa_some():
    b = Batalha()
    assert b.atualizar([lido("Minun", 312)], [lido("Grovyle", 253, 22, True)], 0)
    assert not b.atualizar([], [], 5)
    assert b.ativa and b.adversarios[0]["id"] == 312
    b.atualizar([], [], 20)
    assert not b.ativa and b.adversarios            # o último continua para consulta
    assert b.atualizar([lido("Zubat", 41)], [], 21)
    assert b.meus == []


def test_leitura_ruim_isolada_nao_apaga_a_boa():
    b = Batalha()
    b.atualizar([lido("Minun", 312)], [], 0)
    b.atualizar([lido("M!nxx", None)], [], 1)
    assert b.adversarios[0]["id"] == 312
    b.atualizar([lido("Minun", 312, None, sexo="")], [], 2)
    assert (b.adversarios[0]["level"], b.adversarios[0]["gender"]) == (10, "m")
    b.atualizar([lido("Fofão", None)], [], 3)
    b.atualizar([lido("Fofão", None)], [], 4)
    assert b.adversarios[0]["id"] is None


def test_apelido_e_horda():
    b = Batalha({"fofão": 143})
    b.atualizar([lido("Zubat", 41, n) for n in (5, 6, 7)], [lido("Fofão", None, 44, True)], 0)
    assert b.meus[0]["id"] == 143
    g, = Batalha.grupos(b.adversarios)
    assert g["qtd"] == 3 and g["niveis"] == [5, 6, 7]


def test_regiao_ambigua_mantem_a_atual():
    r = Regiao("hoenn")
    r.atualizar({"hoenn", "kanto"}, "Victory Road")
    assert (r.atual, r.local) == ("hoenn", "Victory Road")
    r.atualizar({"sinnoh"}, "Route 205")
    assert r.atual == "hoenn"                       # uma leitura só não basta
    r.atualizar({"sinnoh"}, "Route 205")
    assert r.atual == "sinnoh"


def test_textos():
    assert texto.evolucao("Level 16") == "Nível 16"
    assert texto.evolucao("use Water Stone") == "Usar Water Stone"
    assert texto.evolucao("high Friendship, Daytime") == "Amizade alta, de dia"
    assert texto.valor("growth", "Medium Slow") == "Médio-lento"
    assert texto.valor("gender", "87.5% male, 12.5% female") == "87,5% macho, 12,5% fêmea"
    assert texto.valor("ev", "2 Sp. Atk, 1 Speed") == "2 Atq. Esp., 1 Velocidade"
    assert texto.vezes(.25) == "¼×"


def test_semelhanca_sem_rapidfuzz(monkeypatch):
    import importlib
    import random
    import sys
    from rapidfuzz.fuzz import ratio as certo
    from pokeoverlay import parecido
    monkeypatch.setitem(sys.modules, "rapidfuzz.fuzz", None)
    puro = importlib.reload(parecido)
    assert puro.ratio is not certo
    nomes = [p["name"] for p in PokeDB().index]
    r = random.Random(1)
    for _ in range(3000):
        a, b = r.choice(nomes), r.choice(nomes)[r.randint(0, 3):]
        assert abs(puro.ratio(a, b) - certo(a, b)) < 1e-6
    monkeypatch.undo()
    importlib.reload(parecido)


def test_confrontos():
    from pokeoverlay.pokedb import confrontos
    c = {t: dict(l) for t, l in confrontos(["Grass", "Dark"])}          # Shiftry
    assert list(c) == ["Efetivo contra", "Inefetivo contra", "Counterado por", "Resiste a"]
    assert set(c["Efetivo contra"]) == {"Water", "Ground", "Rock", "Psychic", "Ghost"}
    assert set(c["Inefetivo contra"]) == {"Steel"}
    assert c["Counterado por"] == {"Bug": 4, "Fire": 2, "Ice": 2, "Fighting": 2, "Poison": 2, "Flying": 2}
    assert c["Resiste a"]["Psychic"] == 0 and len(c["Resiste a"]) == 7
    n = {t: dict(l) for t, l in confrontos(["Normal"])}
    assert n["Efetivo contra"] == {} and n["Inefetivo contra"] == {"Ghost": 0, "Rock": .5, "Steel": .5}


def test_certificados_vao_no_programa(monkeypatch):
    """No NixOS o Python empacotado não acha os do sistema, e nada do Pokémon DB baixava."""
    monkeypatch.setattr(ssl.SSLContext, "load_default_certs", lambda *a, **k: None)
    monkeypatch.setattr(ssl.SSLContext, "set_default_verify_paths", lambda *a, **k: None)
    assert not ssl.create_default_context().get_ca_certs()
    c = contexto_ssl()
    assert len(c.get_ca_certs()) > 100 and c.verify_mode == ssl.CERT_REQUIRED and c.check_hostname


def test_motivo_do_erro_ao_baixar():
    recusa = URLError(ssl.SSLCertVerificationError(1, "CERTIFICATE_VERIFY_FAILED"))
    assert "segura" in motivo(recusa)[0] and motivo(recusa)[1]
    assert "internet" in motivo(URLError("sem rede"))[0] and motivo(TimeoutError())[1]
    assert "404" in motivo(HTTPError("", 404, "", {}, None))[0] and not motivo(HTTPError("", 404, "", {}, None))[1]
    assert not motivo(ValueError("página mudou"))[1]
