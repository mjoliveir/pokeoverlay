#!/bin/sh
# Coloca o PokeOverlay no menu de aplicativos do seu usuário. Não precisa de sudo.
set -e
cd "$(dirname "$0")"
dados="${XDG_DATA_HOME:-$HOME/.local/share}"
mkdir -p "$HOME/.local/bin" "$dados/applications" "$dados/icons/hicolor/256x256/apps"
install -m755 PokeOverlay "$HOME/.local/bin/PokeOverlay"
install -m644 pokeoverlay.png "$dados/icons/hicolor/256x256/apps/pokeoverlay.png"
cat > "$dados/applications/pokeoverlay.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=PokeOverlay
Comment=Informações dos Pokémon da batalha, dentro do PokeMMO
Exec="$HOME/.local/bin/PokeOverlay"
Icon=pokeoverlay
Categories=Game;Utility;
FIM
echo "Pronto. Procure por PokeOverlay no menu de aplicativos."
