if ! type module >/dev/null 2>&1 && [ -r /usr/share/lmod/lmod/init/sh ]; then . /usr/share/lmod/lmod/init/sh; fi
if type module >/dev/null 2>&1; then module use /opt/site/modules; fi
