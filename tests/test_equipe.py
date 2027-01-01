"""Leitura da equipe na barra de ícones. Os ícones daqui são quadrados de pontos com as mesmas cores dos de verdade."""
import json
import random

import numpy as np
import pytest

from pokeoverlay.equipe import Equipe
from pokeoverlay.pokedb import SEED

CORES = json.loads((SEED / "icones.json").read_text("utf8"))
VERDE, VAZIO = (91, 200, 105), (8, 10, 18)


@pytest.fixture(scope="module")
def leitor():
    return Equipe()


def tela(time, x=1301, y=224, vida=None, semente=1, desmaiado=()):
    """Uma janela do jogo de 1366 por 705 com a barra da equipe, medida nas capturas reais."""
    r = random.Random(semente)
    a = np.zeros((705, 1366, 3), np.uint8)
    for j in range(0, 705, 15):         # cenário quadriculado
        for i in range(0, 1366, 15):
            a[j:j + 15, i:i + 15] = r.choice([(206, 214, 186), (222, 214, 190), (120, 60, 64), (70, 150, 160)])
    fundo = a[y - 10:y + 310, x - 5:x + 53]
    fundo[:] = fundo * .3 + np.array([50, 54, 60]) * .7
    for k in range(6):
        t = y + 50 * k
        if k >= len(time):
            for d in range(0, 46, 6):   # vaga vazia: contorno tracejado
                a[t + d:t + d + 3, x], a[t + d:t + d + 3, x + 47] = 135, 135
            continue
        pontos = [tuple(c * 255 // 31 for c in cor[:3]) for cor in CORES[str(time[k])] for _ in range(cor[3])]
        if k in desmaiado:
            pontos = [tuple(int(.36 * c + .64 * f) for c, f in zip(cor, (76, 69, 81))) for cor in pontos]
        onde = [(t + 3 + i // 26, x + 11 + i % 26) for i in range(len(pontos))]
        for (py, px), c in zip(onde, pontos):
            a[py, px] = c
        cheio = 0 if k in desmaiado else round(38 * (1 if vida is None else vida[k]))
        for linha in range(4):
            m = 1 if linha in (0, 3) else 0
            a[t + 38 + linha, x + 5 + m:x + 43 - m] = VAZIO
            a[t + 38 + linha, x + 5 + m:x + 5 + max(cheio - m, 0)] = VERDE
    return a


def test_le_a_equipe(leitor):
    assert leitor.ler(tela([130, 253, 267, 263, 133])) == [130, 253, 267, 263, 133, None]
    assert leitor.ler(tela([130, 253, 267, 263, 133, 445])) == [130, 253, 267, 263, 133, 445]
    assert leitor.ler(tela([445])) == [445] + [None] * 5


def test_vida_pela_metade_e_barra_em_outro_lugar(leitor):
    assert leitor.ler(tela([130, 253, 267], vida=[.6, .9, 1])) == [130, 253, 267, None, None, None]
    assert leitor.ler(tela([130, 253], x=40, y=330)) == [130, 253, None, None, None, None]


def test_sem_barra(leitor):
    a = tela([])
    assert leitor.ler(a) is None and leitor.ler(np.zeros_like(a)) is None


def test_quase_todos_os_pokemon(leitor):
    todos, erros = list(range(1, 650)), []
    random.Random(5).shuffle(todos)
    for i in range(0, 649, 6):
        t = todos[i:i + 6]
        lido = leitor.ler(tela(t, semente=i)) or [0] * 6
        erros += [(certo, v) for certo, v in zip(t, lido) if v != certo]
    assert len(erros) <= 8 and not [e for e in erros if e[1]], erros        # pode não reconhecer, mas nunca troca um por outro


def test_so_muda_com_duas_leituras_e_segura_quem_desmaiou():
    e = Equipe()
    a = tela([130, 253, 267])
    assert not e.atualizar(a) and e.atualizar(a) and not e.atualizar(a)
    assert [p for p in e.atual if p] == [130, 253, 267]
    b = tela([130, 253, 267], desmaiado=(1,))
    assert not e.atualizar(b) and not e.atualizar(b)
    assert [p for p in e.atual if p] == [130, 253, 267]
    b = tela([267, 130, 253], desmaiado=(2,))       # trocou a ordem com ele desmaiado
    assert not e.atualizar(b) and e.atualizar(b)
    assert [p for p in e.atual if p] == [267, 130, 253]
    c = tela([130, 267])
    assert not e.atualizar(c) and e.atualizar(c)
    assert [p for p in e.atual if p] == [130, 267]


def test_desmaiado_conta_como_vaga_ocupada(leitor):
    assert leitor.ler(tela([130, 253, 263, 109], desmaiado=(0,))) == [0, 253, 263, 109, None, None]
    assert leitor.ler(tela([130, 253, 263, 109], desmaiado=(1, 3))) == [130, 0, 263, 0, None, None]
    e, a = Equipe(), tela([130, 253], desmaiado=(0,))
    assert not e.atualizar(a) and e.atualizar(a) and e.atual[:2] == [0, 253]      # nunca visto em pé: fica sem nome
