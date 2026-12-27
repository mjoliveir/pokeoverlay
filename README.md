# PokeOverlay

Um overlay para o PokeMMO que reconhece os Pokémon da batalha e mostra o que importa sobre eles, sem você sair do jogo.

![Painel do PokeOverlay](docs/painel.png)

## O que ele faz

- Reconhece sozinho o adversário e o seu Pokémon, em batalhas simples, duplas e hordas.
- Mostra em que tipo bater, o que evitar, quem é mais rápido, habilidades e status base.
- Lista golpes com o efeito contra o seu Pokémon, evoluções, locais, EVs, captura e o resto da ficha.
- Percebe pela tela em que região você está (Kanto, Johto, Hoenn, Sinnoh ou Unova) e usa os dados do jogo certo.
- Fica escondido em um ícone pequeno dentro da janela do jogo e nunca tira o teclado dele, a não ser enquanto você digita na busca.
- Usa a tabela de tipos da 5ª geração, a mesma do PokeMMO (sem o tipo Fada).

## Instalar

Baixe o arquivo do seu sistema em [Releases](../../releases/latest).

**Windows 10 ou 11:** abra `PokeOverlay.exe`. Na primeira vez o Windows pode avisar que não conhece o programa, porque ele não tem assinatura digital paga: clique em "Mais informações" e em "Executar assim mesmo". É preciso ter o reconhecimento de texto em inglês do Windows, que já vem com o idioma inglês.

**Linux (x86_64):**

```sh
tar xzf PokeOverlay-linux-x64.tar.gz
cd PokeOverlay
./instalar.sh
```

Funciona em X11 e, no Wayland, pelo XWayland. Se o ícone não aparecer no Wayland, o jogo está rodando em Wayland nativo. Abra-o com `SDL_VIDEODRIVER=x11`.

## Usar

1. Abra o PokeMMO e o PokeOverlay, em qualquer ordem.
2. Clique na Poké Bola que aparece dentro do jogo. Ela acende quando há uma batalha.
3. Arraste o ícone ou o topo do painel para mudar de lugar, e o canto de baixo para mudar o tamanho. Ele lembra.
4. Clique com o botão direito no ícone para voltar à posição original ou sair.

Se o seu Pokémon tem apelido, o painel pergunta uma vez qual é a espécie e guarda a resposta.

## Limites

- As placas da batalha somem durante as animações de golpe. O painel mantém a última leitura nesse tempo.
- Kanto e Unova têm rotas com o mesmo número. Nesses casos ele continua na região em que você já estava.
- Os golpes são os de Black 2 e White 2, e os locais são os dos jogos originais. O PokeMMO muda alguns.
- Temas que mudam muito as barras de vida podem impedir a leitura.

## Sobre as regras do PokeMMO

O PokeOverlay só olha a imagem da janela. Ele não lê a memória, não altera o jogo, não mexe na rede e não envia teclas nem cliques. Mesmo assim, é um programa de terceiros, sem aprovação da equipe do PokeMMO. Use por sua conta.

## Desenvolver

```sh
pip install -r requirements.txt pytest pyinstaller
python run.py
python -m pytest
pyinstaller empacotar/PokeOverlay.spec
```

Os testes baixam capturas do projeto [ShakeChecker](https://github.com/ghostpixxel/ShakeChecker) na primeira execução.

## Créditos

Dados e desenhos: [Pokémon Database](https://pokemondb.net), consultado aos poucos e guardado no seu computador. OCR no Linux: [Tesseract](https://github.com/tesseract-ocr/tesseract) (Apache 2.0). Pokémon é marca da Nintendo, Creatures e GAME FREAK. Este projeto não tem ligação com elas nem com o PokeMMO.

Licença [MIT](LICENSE).
