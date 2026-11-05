#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
san_dir=$(mktemp -d)
trap 'rm -f "$san_dir/parent" "$san_dir/child"; rmdir "$san_dir"' EXIT
gcc -std=c11 -O1 -g -fno-builtin -fno-omit-frame-pointer \
    -fsanitize=address,undefined parent.c -o "$san_dir/parent" -pthread -lrt
gcc -std=c11 -O1 -g -fno-builtin -fno-omit-frame-pointer \
    -fsanitize=address,undefined child.c -o "$san_dir/child" -pthread -lrt
LAB_PARENT="$san_dir/parent" LAB_CHILD="$san_dir/child" \
    LAB_RESULTS=tests/sanitizers.json LAB_SANITIZED=1 python3 tests/test_lab.py
