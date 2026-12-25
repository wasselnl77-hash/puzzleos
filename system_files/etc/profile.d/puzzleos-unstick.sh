# Unstick says once what it did by itself, also where no desktop shows notifications.
case $- in *i*)
    if [ /var/lib/unstick/notice.json -nt "$HOME/.local/state/unstick/seen.json" ] && [ -x /usr/bin/unstick ]; then
        /usr/bin/unstick _notice
    fi ;;
esac
