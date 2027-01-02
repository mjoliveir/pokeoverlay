#!/bin/sh
# Coloca o PokeMMO Helper no menu de aplicativos do seu usuário. Não precisa de sudo.
set -e
cd "$(dirname "$0")"
dados="${XDG_DATA_HOME:-$HOME/.local/share}"
mkdir -p "$HOME/.local/bin" "$dados/applications" "$dados/icons/hicolor/256x256/apps"
install -m755 PokeMMO-Helper "$HOME/.local/bin/PokeMMO-Helper"
rm -f "$HOME/.local/bin/PokeOverlay"      # o nome do programa até a versão 1.2.0
install -m644 pokeoverlay.png "$dados/icons/hicolor/256x256/apps/pokeoverlay.png"
abrir="\"$HOME/.local/bin/PokeMMO-Helper\""
if [ -e /etc/NIXOS ]; then      # lá os programas feitos para outras distribuições só abrem pelo steam-run
    abrir="steam-run $abrir"
    command -v steam-run > /dev/null || echo "Falta o steam-run: coloque-o nos pacotes do seu NixOS para o programa abrir."
fi
cat > "$dados/applications/pokeoverlay.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=PokeMMO Helper
Comment=Informações dos Pokémon da batalha, dentro do PokeMMO
Exec=$abrir
Icon=pokeoverlay
Categories=Game;Utility;
FIM
echo "Pronto. Procure por PokeMMO Helper no menu de aplicativos."
