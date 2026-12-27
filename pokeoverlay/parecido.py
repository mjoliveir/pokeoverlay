"""Semelhança entre textos. Usa o rapidfuzz e, onde ele não existe (Android), a mesma conta em Python puro."""
try:
    from rapidfuzz.fuzz import ratio
except ImportError:
    def ratio(a, b):
        """100 × 2 × maior subsequência comum ÷ soma dos tamanhos."""
        if not a and not b:
            return 100.0
        # Subsequência comum com bits: uma operação por letra de b.
        onde = {}
        for i, c in enumerate(a):
            onde[c] = onde.get(c, 0) | 1 << i
        cheio = (1 << len(a)) - 1
        s = cheio
        for c in b:
            u = s & onde.get(c, 0)
            s = ((s + u) | (s - u)) & cheio
        return 200.0 * (len(a) - bin(s).count("1")) / (len(a) + len(b))


def melhor(texto, opcoes, minimo):
    """A opção mais parecida com `texto`, ou None se nenhuma chegar ao mínimo."""
    nota, op = max((ratio(texto, o), o) for o in opcoes)
    return op if nota >= minimo else None
