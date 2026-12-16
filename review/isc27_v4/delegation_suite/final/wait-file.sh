#!/bin/sh
set -eu
i=0
while [ ! -s "$1" ] && [ "$i" -lt 180 ]; do
    sleep 1
    i=$((i+1))
done
test -s "$1"
