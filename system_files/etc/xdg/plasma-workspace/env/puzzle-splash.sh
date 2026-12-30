# Plasma copies its defaults once per user, so accounts from before 0.9 still name KDE's loading screen there. A choice
# made in System Settings is stored elsewhere (~/.config/ksplashrc) and still wins.
pz_d="${XDG_CONFIG_HOME:-$HOME/.config}/kdedefaults"
if [ "$(cat "$pz_d/package" 2> /dev/null)" = org.puzzleos.base ] && [ -w "$pz_d/ksplashrc" ]; then
    sed -i 's/^Theme=org\.kde\.breeze\.desktop$/Theme=org.puzzleos.base/' "$pz_d/ksplashrc" 2> /dev/null || :
fi
unset pz_d
