# White Lion campaign account proxy defaults. Ordinary sbatch inherits this environment.
if [ "$(id -u)" = 39200065 ]; then
    export HTTP_PROXY=http://127.0.0.1:18381 HTTPS_PROXY=http://127.0.0.1:18381
    export http_proxy="$HTTP_PROXY" https_proxy="$HTTPS_PROXY"
    export NO_PROXY="${NO_PROXY:-${no_proxy:-localhost,127.0.0.1,::1}},api.blablador.fz-juelich.de"
    export no_proxy="$NO_PROXY"
fi
