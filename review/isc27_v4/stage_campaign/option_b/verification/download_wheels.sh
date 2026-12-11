#!/bin/sh
set -eu
dest=${1:?supply wheelhouse destination}
here=$(dirname "$0")
python3 -m pip download --only-binary=:all: --platform manylinux2014_x86_64 --python-version 310 --implementation cp --require-hashes -r "$here/science.lock" -d "$dest"
