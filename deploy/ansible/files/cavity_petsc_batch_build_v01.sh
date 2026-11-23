#!/usr/bin/bash
set -euo pipefail
umask 077
export OPENBLAS_NUM_THREADS=1 LD_LIBRARY_PATH=/build/output:/opt/ambit/mpich/lib:/opt/ambit/slurm/lib
export PETSC_ARCH=arch-ambit

case "$1" in
    configure)
        cd /build
        printf '%s  %s\n' \
            '772bb47638f8335e4a5982c48947af250e58061100a817c9e1e2fdc50de2ce95' petsc-3.24.4.tar.gz \
            '12f1a06f966803bc4c03b5ef5e587da182944a6727178d8e7ce62d58586127b4' libopenblas0-pthread_0.3.20+ds-1_amd64.deb | sha256sum -c
        mkdir vendor output
        dpkg-deb -x libopenblas0-pthread_0.3.20+ds-1_amd64.deb vendor
        install -m 0444 "$(find vendor -type f -name 'libopenblasp-r*.so')" /build/output/libopenblas.so.0
        tar -xzf petsc-3.24.4.tar.gz
        cd /build/petsc-3.24.4
        ./configure PETSC_ARCH="$PETSC_ARCH" --with-cc=/opt/ambit/mpich/bin/mpicc \
            --with-cxx=0 --with-fc=0 --with-batch=1 \
            --with-blaslapack-lib=/build/output/libopenblas.so.0 --with-debugging=0 \
            --with-shared-libraries=0 --with-scalar-type=real --with-precision=double \
            --with-64-bit-indices=0 --with-x=0 --with-ssl=0 --with-c2html=0 --with-make-np=2 \
            COPTFLAGS='-O3 -g0'
        ;;
    test)
        cd /build/petsc-3.24.4
        exec ./conftest-arch-ambit
        ;;
    build)
        cd /build/petsc-3.24.4
        if [[ -f ./reconfigure-arch-ambit.py ]]; then
            /usr/bin/python3 ./reconfigure-arch-ambit.py
        fi
        test -f "$PETSC_ARCH/lib/petsc/conf/petscvariables"
        make -j2 PETSC_DIR=/build/petsc-3.24.4 PETSC_ARCH="$PETSC_ARCH" all
        test -s "$PETSC_ARCH/lib/libpetsc.a"
        sha256sum "$PETSC_ARCH/lib/libpetsc.a" src/snes/tutorials/ex19.c "$PETSC_ARCH/include/petscconf.h" \
            "$PETSC_ARCH/lib/petsc/conf/petscvariables" /build/output/libopenblas.so.0 > /build/petsc-build.sha256
        ;;
    *) exit 64 ;;
esac
