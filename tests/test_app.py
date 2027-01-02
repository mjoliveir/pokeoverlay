"""O overlay inteiro com um jogo simulado: capturas reais, cliques e arrastos. As janelas ficam fora da área visível."""
import json
from urllib.error import URLError

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QEventLoop, QPoint, Qt, QTimer
from PySide6.QtGui import QHelpEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import pokeoverlay.app as A
from pokeoverlay.pokedb import PokeDB
from pokeoverlay.ui import pecas
from pokeoverlay.ui.pecas import Grade, Item, Lutador, Opcao, Rotulo
from pokeoverlay.ui.competitivo import Vagas
from test_equipe import tela as tela_da_equipe
from test_visao import imagem

X0, Y0 = -6000, 100
FICHA = dict(abilities=[{"name": "Teste", "hidden": False, "desc": "Texto."}], evolution=[], locations=[], dex=[],
             moves={}, species="Teste", gender="50% male, 50% female", ev="1 HP", catch="45", exp="60",
             growth="Fast", friendship="70", eggs="Field", cycles="20", height="1.0 m", weight="5.0 kg")


@pytest.fixture
def jogo(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    app.setWindowIcon(A.tema.icone_app())
    tela = {"img": np.zeros((705, 1366, 3), np.uint8), "rect": (X0, Y0, 1366, 705), "frente": 1, "foco": [], "pedidos": []}
    s = A.system
    monkeypatch.setattr(s, "find_game", lambda: (1, ""))
    monkeypatch.setattr(s, "client_rect", lambda h: tela["rect"])
    monkeypatch.setattr(s, "capture", lambda h: tela["img"])
    monkeypatch.setattr(s, "foreground", lambda: tela["frente"])
    monkeypatch.setattr(s, "keep_on_top", lambda w: None)
    monkeypatch.setattr(s, "accept_focus", lambda w, on: tela["foco"].append(on))
    monkeypatch.setattr(s, "give_focus", lambda h: tela["foco"].append("jogo"))
    monkeypatch.setattr(PokeDB, "cached", lambda self, pid: {**self.by_id[pid], **FICHA})
    monkeypatch.setattr(PokeDB, "fetch_sprite", lambda self, pid: None)
    monkeypatch.setattr(A.Preferencias.__init__, "__defaults__", (tmp_path / "config.json",))
    o = A.Overlay(app)
    o.tela, o.cfg = tela, tmp_path / "config.json"
    respira(300)
    yield o
    o.vigia.parar()
    o.vigia.wait(8000)
    o.relogio.stop()
    o.tray.hide()
    for w in (o.painel, o.icone):
        w.close()


def respira(ms):
    """Deixa o programa rodar. O QTest.qWait segura o Python e quase para a leitura, que roda ao lado."""
    laco = QEventLoop()
    QTimer.singleShot(ms, laco.quit)
    laco.exec()


def espera(cond, ms=15000):
    for _ in range(ms // 50):
        if cond():
            return True
        respira(50)
    return False


def textos(painel):
    return [w.t for w in painel.rolagem.widget().findChildren(Rotulo)]


def arrasta(w, de, d):
    # Eventos com a posição global certa, como os do mouse de verdade, mesmo com a janela andando junto.
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    g = w.mapToGlobal(de)
    for tipo, p, b in ((QEvent.MouseButtonPress, g, Qt.LeftButton), (QEvent.MouseMove, g + d / 2, Qt.LeftButton),
                       (QEvent.MouseMove, g + d, Qt.LeftButton), (QEvent.MouseButtonRelease, g + d, Qt.NoButton)):
        botao = Qt.NoButton if tipo == QEvent.MouseMove else Qt.LeftButton
        QApplication.sendEvent(w, QMouseEvent(tipo, QPointF(w.mapFromGlobal(p)), QPointF(p), botao, b, Qt.NoModifier))


def test_comeca_escondido_e_abre_no_icone(jogo):
    assert jogo.icone.isVisible() and not jogo.painel.isVisible()
    QTest.mouseClick(jogo.icone, Qt.LeftButton)
    assert jogo.painel.isVisible() and not jogo.icone.isVisible()
    QTest.mouseClick(jogo.painel.b_fechar, Qt.LeftButton)
    assert jogo.icone.isVisible() and not jogo.painel.isVisible()


def test_some_quando_outra_janela_esta_na_frente(jogo):
    jogo.tela["frente"] = 999
    assert espera(lambda: not jogo.icone.isVisible(), 1000)
    jogo.tela["frente"] = 1
    assert espera(lambda: jogo.icone.isVisible(), 1000)
    jogo.tela["rect"] = None        # minimizado
    assert espera(lambda: not jogo.icone.isVisible(), 1000)


def test_segue_a_janela_e_lembra_o_lugar(jogo):
    jogo.abrir(True)
    antes = jogo.painel.pos()
    jogo.tela["rect"] = (X0 + 50, Y0 + 30, 1366, 705)
    assert espera(lambda: jogo.painel.pos() == antes + QPoint(50, 30), 1000)
    tam = jogo.painel.size()
    arrasta(jogo.painel.topo, QPoint(jogo.painel.topo.width() // 2, 4), QPoint(-300, -120))
    assert jogo.painel.pos() == antes + QPoint(-250, -90) and jogo.painel.size() == tam
    arrasta(jogo.painel.canto, QPoint(8, 8), QPoint(40, 60))
    assert (jogo.painel.width(), jogo.painel.height()) == (tam.width() + 40, tam.height() + 60)
    assert jogo.painel.pos() == antes + QPoint(-250, -90)
    assert json.loads(jogo.cfg.read_text("utf8"))["tamanho"] == [tam.width() + 40, tam.height() + 60]
    jogo.posicao_original()
    assert jogo.painel.pos() == antes + QPoint(50, 30) and jogo.painel.size() == tam


def test_maximizar_e_voltar(jogo):
    jogo.abrir(True)
    painel, antes = jogo.painel, jogo.painel.geometry()
    QTest.mouseClick(painel.b_max, Qt.LeftButton)
    assert painel.maximizado and not painel.canto.isVisible()
    cheio = jogo.rect.adjusted(A.FOLGA, A.FOLGA, -A.FOLGA, -A.FOLGA)
    assert painel.geometry() == cheio
    arrasta(painel.topo, QPoint(600, 4), QPoint(-300, 120))      # maximizado, não sai do lugar
    assert painel.geometry() == cheio and json.loads(jogo.cfg.read_text("utf8"))["tamanho"] is None
    jogo.tela["rect"] = (X0, Y0, 1000, 600)                      # acompanha o tamanho do jogo
    assert espera(lambda: painel.width() == 1000 - 2 * A.FOLGA, 1000)
    jogo.tela["rect"] = (X0, Y0, 1366, 705)
    assert espera(lambda: painel.geometry() == cheio, 1000)
    jogo.abrir(False)
    jogo.abrir(True)
    assert painel.geometry() == cheio and json.loads(jogo.cfg.read_text("utf8"))["maximizado"]
    QTest.mouseClick(painel.b_max, Qt.LeftButton)
    assert painel.geometry() == antes and painel.canto.isVisible()
    QTest.mouseDClick(painel.topo, Qt.LeftButton, pos=QPoint(100, 2))
    assert painel.maximizado
    jogo.posicao_original()
    assert painel.geometry() == antes


def test_ficha_em_duas_colunas_quando_ha_espaco(jogo):
    painel = jogo.painel
    jogo.abrir(True)
    painel.abrir_pagina(94)
    texto = lambda t: next(w for w in painel.rolagem.widget().findChildren(Rotulo) if w.t == t)
    x = lambda t: texto(t).mapTo(painel, QPoint(0, 0)).x()
    assert x("Efetivo contra") == x("Habilidades")
    jogo.maximizar(True)
    respira(50)
    assert x("Habilidades") > x("Efetivo contra") + 300
    jogo.maximizar(False)
    respira(50)
    assert x("Efetivo contra") == x("Habilidades")


def test_arrastar_o_icone_nao_abre_o_painel(jogo):
    p = jogo.icone.pos()
    arrasta(jogo.icone, QPoint(20, 20), QPoint(-400, 100))
    assert jogo.icone.pos() == p + QPoint(-400, 100) and not jogo.painel.isVisible()


def test_batalha_abas_e_troca_de_pokemon(jogo):
    jogo.abrir(True)
    jogo.tela["img"] = imagem("full_health_nidoran_female")
    assert espera(lambda: jogo.painel.batalha.adversarios and jogo.painel.batalha.meus)
    nomes = lambda: [w.nome for w in jogo.painel.area_lut.findChildren(Lutador) if w.isVisible()]
    assert espera(lambda: nomes() == ["Nidoran♀", "Staryu"], 1000)
    for n, b in jogo.painel.abas.items():
        QTest.mouseClick(b, Qt.LeftButton)
        assert jogo.painel.aba == n
    assert espera(lambda: nomes() == ["Nidoran♀", "Staryu"], 1000)
    b = [w for w in jogo.painel.area_lut.findChildren(Lutador) if w.isVisible() and w.nome == "Staryu"][0]
    QTest.mouseClick(b, Qt.LeftButton)
    assert jogo.painel.escolha == ("meu", 0)
    jogo.tela["img"] = imagem("double_battle_red_health_burn")
    assert espera(lambda: nomes() == ["Raichu", "Gyarados", "Infernape", "Staraptor"])
    assert jogo.painel.escolha == ("adv", 0)        # inimigo novo puxa a seleção de volta


def test_busca_pega_o_teclado_e_devolve_ao_jogo(jogo):
    jogo.abrir(True)
    jogo.tela["foco"].clear()
    QTest.mouseClick(jogo.painel.b_busca, Qt.LeftButton)
    assert jogo.tela["foco"] == [True] and jogo.painel.campo.isVisible()
    QTest.keyClicks(jogo.painel.campo, "gar")
    respira(50)
    assert [i.e for i in jogo.painel.rolagem.widget().findChildren(Item)][:2] == ["Gardevoir", "Garchomp"]
    QTest.keyClick(jogo.painel.campo, Qt.Key_Return)
    assert jogo.painel.consulta == 282 and not jogo.painel.campo.isVisible()
    assert False in jogo.tela["foco"]
    QTest.mouseClick(jogo.painel.b_busca, Qt.LeftButton)
    QTest.keyClick(jogo.painel.campo, Qt.Key_Escape)
    assert not jogo.painel.buscando


def test_apelido_e_lembrado(jogo):
    jogo.vigia.parar()
    jogo.vigia.wait(8000)
    jogo.abrir(True)
    r = {"raw": "Fofão", "id": None, "level": 44, "gender": "", "mine": True, "x": 900, "y": 280, "scale": 1}
    jogo._leitura([], [r])
    b = [w for w in jogo.painel.rolagem.widget().findChildren(Opcao) if w.forte][0]
    QTest.mouseClick(b, Qt.LeftButton)
    QTest.keyClicks(jogo.painel.campo, "snorlax")
    QTest.keyClick(jogo.painel.campo, Qt.Key_Return)
    assert jogo.painel.batalha.meus[0]["id"] == 143
    assert json.loads(jogo.cfg.read_text("utf8"))["apelidos"] == {"fofão": 143}


def test_busca_de_golpes_abre_a_pagina_e_volta(jogo):
    from pokeoverlay.ui.pecas import Elo, Golpes
    painel = jogo.painel
    corpo = lambda tipo: painel.rolagem.widget().findChildren(tipo)
    jogo.abrir(True)
    jogo.tela["img"] = imagem("full_health_nidoran_female")
    assert espera(lambda: painel.batalha.adversarios and painel.batalha.meus)
    QTest.mouseClick(painel.b_busca, Qt.LeftButton)
    QTest.keyClicks(painel.campo, "flamet")
    respira(50)
    QTest.mouseClick(corpo(Item)[0], Qt.LeftButton)
    assert painel.consulta == "golpe:flamethrower" and not painel.buscando
    assert [w.nome for w in painel.area_lut.findChildren(Lutador)][-1] == "Flamethrower"
    quem = corpo(Item)[0]
    QTest.mouseClick(quem, Qt.LeftButton)                   # um Pokémon que aprende o golpe
    assert isinstance(painel.consulta, int)
    painel.trocar_aba("Resumo")
    assert not corpo(Elo)                                          # "Teste" não é uma habilidade de verdade
    tabela = painel._tabela([["1", "ThunderShock", "Electric", "special", "40", "100"]])
    tabela.clicado.emit("ThunderShock")
    assert painel.consulta == "golpe:thunder-shock"
    for esperado in (int, "golpe:flamethrower", "adv"):
        QTest.mouseClick([b for b in corpo(Opcao) if b.text() == "‹ Voltar"][0], Qt.LeftButton)
        if esperado is int:
            assert isinstance(painel.consulta, int)
        else:
            assert esperado in (painel.consulta, painel.escolha[0])
    assert not painel.pilha
    t = Golpes([["", "Tackle", "Normal", "physical", "50", "100"]])
    t.resize(320, 60)
    vistos = []
    t.clicado.connect(vistos.append)
    QTest.mouseClick(t, Qt.LeftButton, pos=QPoint(20, 30))
    QTest.mouseClick(t, Qt.LeftButton, pos=QPoint(20, 5))    # o cabeçalho não abre nada
    assert vistos == ["Tackle"]


def test_aba_de_tiers(jogo, monkeypatch):
    painel, pedidos = jogo.painel, []
    monkeypatch.setattr(jogo, "pedir_sprite", pedidos.append)
    painel.pedir_sprite.disconnect()
    painel.pedir_sprite.connect(jogo.pedir_sprite)
    monkeypatch.setattr(painel.db, "sprite_path", lambda pid: jogo.cfg.parent / f"{pid}.png")
    grades = lambda: painel.rolagem.widget().findChildren(Grade)
    jogo.abrir(True)
    assert [n for n, b in painel.abas.items() if b.isVisible()] == ["Resumo", "Time", "Tiers"]      # sem batalha também
    QTest.mouseClick(painel.abas["Tiers"], Qt.LeftButton)
    respira(100)
    assert len(grades()) == 3 and 0 < len(set(pedidos)) < 60       # só pede os desenhos que estão à vista
    antes = grades()[0]
    jogo._chegou(-pedidos[0], "")
    assert grades()[0] is antes                                    # não remonta a lista a cada desenho
    QTest.mouseClick([b for b in painel.rolagem.widget().findChildren(Opcao) if b.text() == "UU"][0], Qt.LeftButton)
    respira(50)
    g, = grades()
    pid, nome, _ = g.quem[1]
    dicas, meio = [], g.quadro(1).center().toPoint()
    monkeypatch.setattr(pecas.QToolTip, "showText", lambda pos, t, w: dicas.append(t))
    QApplication.sendEvent(g, QHelpEvent(QEvent.ToolTip, meio, g.mapToGlobal(meio)))
    assert dicas and dicas[0].startswith(f"{nome}: ")
    QTest.mouseClick(g, Qt.LeftButton, pos=g.quadro(1).center().toPoint())
    assert painel.consulta == pid and painel.aba == "Resumo"
    QTest.mouseClick([b for b in painel.rolagem.widget().findChildren(Opcao) if b.text() == "‹ Voltar"][0], Qt.LeftButton)
    assert painel.aba == "Tiers" and painel.tier == "UU" and len(grades()) == 1
    jogo.tela["img"] = imagem("full_health_nidoran_female")        # a batalha que começa volta a mostrar o adversário
    assert espera(lambda: painel.batalha.adversarios and painel.aba == "Resumo")
    QTest.mouseClick(painel.abas["Tiers"], Qt.LeftButton)
    respira(50)
    QTest.mouseClick([w for w in painel.area_lut.findChildren(Lutador) if w.isVisible()][0], Qt.LeftButton)
    assert painel.aba == "Resumo" and painel.escolha == ("adv", 0)


def test_aba_meta(jogo):
    painel = jogo.painel
    jogo.abrir(True)
    painel.abrir_pagina(253)
    QTest.mouseClick(painel.abas["Meta"], Qt.LeftButton)
    assert "Ele ainda evolui" in textos(painel)
    QTest.mouseClick(next(i for i in painel.rolagem.widget().findChildren(Item) if i.e == "Sceptile"), Qt.LeftButton)
    assert painel.aba == "Meta" and painel.consulta == 254
    selos = painel.rolagem.widget().findChildren(pecas.Selo)
    assert len(selos) >= 2 and all(s.t in "SABCDEF" for s in selos)
    assert {"Item", "Habilidade", "Natureza", "EVs"} <= set(textos(painel))
    tabela = painel.rolagem.widget().findChildren(pecas.Golpes)[0]
    hp = next(i for i, (r, _) in enumerate(tabela.l) if r[1].startswith("Hidden Power"))
    tabela.clicado.emit(tabela.l[hp][0][1])
    assert painel.consulta == "golpe:hidden-power"
    for pid in (201, 129, 150, 479, 113):        # sem moveset, só a evolução, lendário, com formas e que compete sem evoluir
        painel.abrir_pagina(pid)
        painel.trocar_aba("Meta")
        assert len(textos(painel)) >= 1


def test_aba_time(jogo):
    painel = jogo.painel
    jogo.abrir(True)
    QTest.mouseClick(painel.abas["Time"], Qt.LeftButton)
    vagas = lambda: painel.rolagem.widget().findChildren(Vagas)
    pronto = lambda: painel._contando is None
    assert vagas()[0].quem == [] and any("Ainda não vi" in t for t in textos(painel))
    # A equipe lida na tela entra sozinha, e cada mudança refaz os times.
    jogo.tela["img"] = tela_da_equipe([130, 253, 267])
    assert espera(lambda: painel.time == ["130", "253", "267"])
    assert espera(pronto)
    assert [q[1] for q in vagas()[0].quem] == ["Gyarados", "Grovyle", "Beautifly"] and len(vagas()) >= 3
    assert {"Ideia", "Começo", "Fim", "Vantagem"} <= set(textos(painel))       # a estratégia já vem escrita
    abre = next(b for b in painel.rolagem.widget().findChildren(Opcao) if b.text() == "Por que cada um")
    QTest.mouseClick(abre, Qt.LeftButton)
    assert any(t.startswith("Gyarados: ") for t in textos(painel)) and any(t.startswith("Golpes: ") for t in textos(painel))
    antes = [q[1] for q in vagas()[1].quem]
    assert len(antes) == 6 and {"Gyarados", "Sceptile", "Beautifly"} < set(antes)
    meu = vagas()[0]
    QTest.mouseClick(meu, Qt.LeftButton, pos=meu.xis(2).center().toPoint())
    assert painel.time == ["130", "253"] and json.loads(jogo.cfg.read_text("utf8"))["time"] == ["130", "253"]
    assert espera(pronto) and "Beautifly" not in [q[1] for q in vagas()[1].quem]
    # Colocar: a vaga vazia abre a busca, que só mostra quem ainda pode entrar.
    meu = vagas()[0]
    QTest.mouseClick(meu, Qt.LeftButton, pos=meu.quadro(4).center().toPoint())
    assert painel.buscando and painel.para_time
    painel.campo.setText("gyara")
    assert not painel._resultados()
    painel.campo.setText("scizor")
    painel._primeiro()
    assert painel.time == ["130", "253", "212"] and not painel.para_time and painel.aba == "Time"
    assert espera(pronto)
    usar = next(b for b in painel.rolagem.widget().findChildren(Opcao) if b.text() == "Usar este time")
    nota = next(s for s in painel.rolagem.widget().findChildren(pecas.Selo) if "Equilibrado" in s.v or "sivo" in s.v)
    QTest.mouseClick(usar, Qt.LeftButton)
    assert len(painel.time) == 6 and espera(pronto)
    assert painel.rolagem.widget().findChildren(pecas.Selo)[0].t == nota.t
    # Ler o jogo de novo não desfaz o que foi montado à mão; o botão volta para o time do jogo.
    volta = next(b for b in painel.rolagem.widget().findChildren(Opcao) if b.text() == "Usar o time do jogo")
    QTest.mouseClick(volta, Qt.LeftButton)
    assert painel.time == ["130", "253", "267"]
    QTest.mouseClick(next(b for b in painel.rolagem.widget().findChildren(Opcao) if b.text() == "Jogar no NU"), Qt.LeftButton)
    assert espera(pronto) and any("Não pode entrar no NU: Gyarados" in t for t in textos(painel))


def test_regioes_do_time(jogo):
    painel = jogo.painel
    jogo.abrir(True)
    painel._mudar_time(["130", "253"])
    painel.trocar_aba("Time")
    pronto = lambda: painel._contando is None
    pilula = lambda nome: next(b for b in painel.rolagem.widget().findChildren(Opcao) if b.text() == nome)
    nomes = lambda: {q[1] for v in painel.rolagem.widget().findChildren(Vagas)[1:] for q in v.quem}
    assert espera(pronto) and painel.regioes == ["hoenn"] and pilula("Hoenn").isChecked()      # começa só com a região atual
    assert "Chansey" not in nomes() and "Rotom-Wash" not in nomes()
    assert any(t.count(" em ") and "(Hoenn)" in t for t in textos(painel))
    # Chegar a outra região a coloca na lista, e a lista fica guardada.
    painel.mudar_regiao("sinnoh")
    painel._refazer()
    assert painel.regioes == ["sinnoh", "hoenn"] and json.loads(jogo.cfg.read_text("utf8"))["regioes"] == ["hoenn", "sinnoh"]
    assert espera(pronto) and nomes() & {"Chansey", "Rotom-Wash", "Garchomp", "Scizor"}
    QTest.mouseClick(pilula("Sinnoh"), Qt.LeftButton)
    assert painel.regioes == ["hoenn"] and espera(pronto)
    QTest.mouseClick(pilula("Jogo inteiro"), Qt.LeftButton)
    assert painel.regioes == [] and espera(pronto) and pilula("Jogo inteiro").isChecked()
    painel.mudar_regiao("unova")
    assert painel.regioes == []         # quem escolheu o jogo inteiro continua com ele
    QTest.mouseClick(pilula("Kanto"), Qt.LeftButton)
    assert painel.regioes == ["kanto"]
    QTest.mouseClick(pilula("Kanto"), Qt.LeftButton)
    assert painel.regioes == []         # desmarcar a última volta ao jogo inteiro


def test_abas_em_uma_ou_duas_linhas(jogo):
    painel = jogo.painel
    jogo.abrir(True)
    painel.abrir_pagina(130)
    for largura, duas in ((348, True), (312, True), (700, False)):
        painel.resize(largura, 480)
        respira(60)
        assert (painel.abas["Time"].mapTo(painel, QPoint()).y() > painel.abas["Resumo"].mapTo(painel, QPoint()).y()) == duas


def test_filtros_da_busca(jogo):
    painel = jogo.painel
    jogo.abrir(True)
    QTest.mouseClick(painel.b_busca, Qt.LeftButton)
    for nome in ("Golpes", "Habilidades", "Itens", "Locais", "Tipos", "Naturezas", "Pokémon"):
        b = [b for b in painel.rolagem.widget().findChildren(Opcao) if b.text() == nome][0]
        QTest.mouseClick(b, Qt.LeftButton)
        assert painel.buscando and len(painel.rolagem.widget().findChildren(Item)) > 15, nome


def test_avisa_quando_nada_baixa_e_tenta_de_novo(jogo, monkeypatch, tmp_path):
    painel, feitos, rede = jogo.painel, [], {"ok": False}

    def baixar(self, pid, *_):
        feitos.append(pid)
        if not rede["ok"]:
            raise URLError("sem rede")
    monkeypatch.setattr(PokeDB, "cached", lambda self, pid: None)
    monkeypatch.setattr(PokeDB, "fetch", baixar)
    monkeypatch.setattr(PokeDB, "fetch_sprite", baixar)
    monkeypatch.setattr(PokeDB, "sprite_path", lambda self, pid: tmp_path / f"{pid}.png")
    QTest.mouseClick(jogo.icone, Qt.LeftButton)
    assert painel.faixa.isHidden()
    painel.abrir_pagina(25)
    assert espera(lambda: not painel.faixa.isHidden() and 25 in painel.erros, 4000)
    assert "internet" in painel.faixa.findChild(Rotulo).t and "Esta parte ainda não foi baixada." in textos(painel)
    respira(300)
    assert feitos.count(25) == 2            # a página e o desenho, sem insistir sozinho
    rede["ok"] = True
    QTest.mouseClick(painel.faixa.findChild(Opcao), Qt.LeftButton)
    assert espera(lambda: painel.faixa.isHidden() and not painel.erros, 4000)
    assert feitos.count(25) >= 4
