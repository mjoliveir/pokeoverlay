# ![PokeMMO Helper](docs/batalha.svg)

Um overlay para o PokeMMO que reconhece os Pokémon da batalha e mostra o que importa sobre eles, sem você sair do jogo. Até a versão 1.2.0 ele se chamava PokeOverlay.

![Painel do PokeMMO Helper](docs/painel.png)

## O que ele faz

- Reconhece sozinho o adversário e o seu Pokémon, em batalhas simples, duplas e hordas.
- Diz se compensa investir em cada Pokémon: mostra o tier competitivo dele no PvP do PokeMMO (OU, UU ou NU), já contando as evoluções.
- Tem uma aba Tiers com a lista competitiva inteira, para consultar a qualquer hora, mesmo sem batalha. Clicar em um Pokémon abre a ficha dele.
- Tem uma aba Meta em cada Pokémon, com os melhores movesets dele (golpes, item, habilidade, natureza e EVs) e uma nota de S a F para cada um.
- Tem uma aba Time que lê a sua equipe no jogo, dá uma nota de S a F e monta os melhores times com ela. Você tira e coloca Pokémon, e as contas são refeitas na hora.
- Mostra contra que tipos ele é efetivo ou inefetivo, por quem é counterado, a que resiste, quem é mais rápido, habilidades e status base.
- Lista golpes com o efeito contra o seu Pokémon, evoluções, locais, EVs, captura e o resto da ficha.
- Busca qualquer coisa: Pokémon, golpes, habilidades, itens, tipos, naturezas e locais. A página do golpe mostra poder, efeito, quem aprende e quanto ele causa no adversário que está na tela.
- Percebe pela tela em que região você está (Kanto, Johto, Hoenn, Sinnoh ou Unova) e usa os dados do jogo certo.
- Fica escondido em um ícone pequeno dentro da janela do jogo e nunca tira o teclado dele, a não ser enquanto você digita na busca.
- Usa a tabela de tipos da 5ª geração, a mesma do PokeMMO (sem o tipo Fada).

## Instalar

Baixe o arquivo do seu sistema em [Releases](../../releases/latest).

**Windows 10 ou 11:** abra `PokeMMO-Helper.exe`. Na primeira vez o Windows pode avisar que não conhece o programa, porque ele não tem assinatura digital paga: clique em "Mais informações" e em "Executar assim mesmo". É preciso ter o reconhecimento de texto em inglês do Windows, que já vem com o idioma inglês.

**Linux (x86_64):**

```sh
tar xzf PokeMMO-Helper-linux-x64.tar.gz
cd PokeMMO-Helper
./instalar.sh
```

Funciona em X11 e, no Wayland, pelo XWayland. Se o ícone não aparecer no Wayland, o jogo está rodando em Wayland nativo. Abra-o com `SDL_VIDEODRIVER=x11`.

**NixOS:** ponha o `steam-run` nos seus pacotes antes de rodar o `./instalar.sh`. O instalador percebe o NixOS e cria o atalho do menu já com ele. Para abrir pelo terminal:

```sh
steam-run ~/.local/bin/PokeMMO-Helper
```

As dezenas de linhas de `Fontconfig` que aparecem no terminal não atrapalham.

**Se desenhos, evoluções e habilidades não aparecerem,** o painel mostra um aviso com o motivo. Os detalhes ficam em `~/.local/share/PokeOverlay/log.txt`. O programa leva os próprios certificados e também respeita `SSL_CERT_FILE` e `SSL_CERT_DIR`, se você usar certificados seus.

**Android 8 ou mais novo (celular de 64 bits):** a versão de celular sai separada e ainda não tem as abas Meta e Time. Em [todas as versões](../../releases), baixe no celular o arquivo `.apk` mais recente e abra o arquivo. O Android pede para permitir a instalação pelo navegador e pode avisar que o app não veio da Play Store. Depois:

1. Abra o PokeMMO Helper e toque em "Jogar com o overlay".
2. Permita que ele apareça sobre os outros apps. Se o Android disser que a configuração é restrita, abra Configurações, Apps, PokeMMO Helper, toque nos três pontos e em "Permitir configurações restritas".
3. Aceite a captura de tela. Se ele perguntar o que capturar, escolha a tela inteira. O PokeMMO abre em seguida.

O Android pede essa última permissão de novo sempre que a captura para, por exemplo quando a tela é bloqueada. A Poké Bola mostra um sinal de pausa: toque nela para continuar. Para desligar, arraste a Poké Bola até o X.

## Usar

1. Abra o PokeMMO e o PokeMMO Helper, em qualquer ordem.
2. Clique na Poké Bola que aparece dentro do jogo. Ela acende quando há uma batalha.
3. Arraste o ícone ou o topo do painel para mudar de lugar, e o canto de baixo para mudar o tamanho. O quadradinho embaixo do X maximiza: o painel ocupa a janela do jogo, e outro clique volta ao tamanho de antes. Ele lembra.
4. Clique na lupa para buscar. Os nomes são em inglês, como no jogo, mas "fogo", "rota 110" e "tm35" também funcionam. Clicar em um golpe, em uma habilidade ou em um Pokémon abre a página dele, e "Voltar" retorna.
5. Clique com o botão direito no ícone para voltar à posição original ou sair.

**Aba Meta:** aparece com um Pokémon aberto. Se ele ainda evolui, ela mostra a nota da forma final e leva até ela.

**Aba Time:** começa com a equipe que está na tela do jogo. Use o X para tirar um Pokémon e uma vaga vazia para colocar outro. Ela mostra o que falta ao time, do que ele sofre, os times recomendados com os seus Pokémon e as trocas que mais ajudam. Cada time vem com a estratégia (como começar, o que fazer no meio e como terminar), a vantagem sobre o seu, o que ainda é perigoso e o motivo de cada Pokémon. Você escolhe de que regiões ela pode completar o time: começa com a que você está jogando, cada região nova em que você jogar entra sozinha, e "Jogo inteiro" libera todas. Cada Pokémon sugerido diz onde pegar: lugar, nível e chance. "Usar este time" copia um recomendado para você continuar mexendo, e "Usar o time do jogo" desfaz tudo. Dá para montar para o OU, o UU ou o NU.

No celular é igual: toque na Poké Bola, arraste o painel pela faixa de cima e mude o tamanho pelo canto de baixo. Ele guarda um lugar para o celular em pé e outro para deitado.

Se o seu Pokémon tem apelido, o painel pergunta uma vez qual é a espécie e guarda a resposta.

## Limites

- As placas da batalha somem durante as animações de golpe. O painel mantém a última leitura nesse tempo.
- No celular, um nome que esteja embaixo do painel aberto não pode ser lido. Com o painel recolhido ele lê a tela toda, então vale arrastá-lo para um canto livre.
- Kanto e Unova têm rotas com o mesmo número. Nesses casos ele continua na região em que você já estava.
- Os golpes são os de Black 2 e White 2, e a lista completa de locais é a dos jogos originais. O PokeMMO muda alguns. O "Onde pegar" e o "No PokeMMO" usam dados do próprio jogo, de agosto de 2026, e mostram só o melhor lugar de cada região.
- O tier é o de dezembro de 2026, montado a partir das mudanças publicadas no fórum oficial. Ele muda todo mês; o do jogo é sempre o que vale.
- As notas dos movesets e dos times são estimativas. Elas juntam o tier, os movesets e 55 times de exemplo do fórum oficial e um simulador de duelos no nível 50, que não prevê trocas nem sorte. As listas de movesets do fórum são de outubro de 2023. Quem não está nelas recebe movesets calculados.
- A equipe é lida na barra de ícones do tema padrão do jogo, com a interface em 100%. Em outro tema ou tamanho, coloque os Pokémon na aba Time. Um Pokémon desmaiado só é reconhecido se o programa já o viu em pé.
- Temas que mudam muito as barras de vida podem impedir a leitura.

## Sobre as regras do PokeMMO

O PokeMMO Helper só olha a imagem da tela. Ele não lê a memória, não altera o jogo, não mexe na rede e não envia teclas nem cliques. Mesmo assim, é um programa de terceiros, sem aprovação da equipe do PokeMMO. Use por sua conta.

## Desenvolver

```sh
pip install -r requirements.txt pytest pyinstaller
python run.py
python -m pytest
pyinstaller empacotar/PokeMMO-Helper.spec
```

Para o Android, com o JDK 21 e o Android SDK: `cd android && ./gradlew :app:assembleDebug`. A pasta `android/` só tem as janelas e a captura; a leitura e os dados são os mesmos arquivos de `pokeoverlay/`.

As notas e os movesets ficam em `pokeoverlay/seed/meta.json` e `duelos.bin`. Para refazê-los: `python ferramentas/gerar_meta.py pokemon_species.csv pokemon.csv`, com as duas tabelas do PokéAPI. Os locais de captura: `python ferramentas/gerar_onde.py monsters.json`.

Os testes baixam capturas do projeto [ShakeChecker](https://github.com/ghostpixxel/ShakeChecker) na primeira execução.

## Créditos

Valores da 5ª geração e quem aprende cada golpe: [PokéAPI](https://github.com/PokeAPI/pokeapi) (BSD). Tiers de PvP: [fórum do PokeMMO](https://forums.pokemmo.com/index.php?/forum/23-competition-alley/). Dados e desenhos: [Pokémon Database](https://pokemondb.net), consultado aos poucos e guardado no seu aparelho. Locais de captura: lista exportada pelo cliente do PokeMMO, copiada de [PokeMMO-Data](https://github.com/Team-Porygon-PokeMMO/PokeMMO-Data). OCR no Linux: [Tesseract](https://github.com/tesseract-ocr/tesseract) (Apache 2.0). OCR no Android: ML Kit, no próprio aparelho. Pokémon é marca da Nintendo, Creatures e GAME FREAK. Este projeto não tem ligação com elas nem com o PokeMMO.

Licença [MIT](LICENSE).
