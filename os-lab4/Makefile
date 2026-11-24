CC = gcc
CFLAGS = -std=c11 -O2 -Wall -Wextra -Werror

.PHONY: all test clean
all: linked runtime libfirst.so libsecond.so

lib%.so: %.c api.h
	$(CC) $(CFLAGS) -fPIC -shared $< -o $@ -lm

linked: linked.c commands.c api.h libfirst.so
	$(CC) $(CFLAGS) linked.c commands.c -o $@ -L. -lfirst -Wl,-rpath,'$$ORIGIN'

runtime: runtime.c commands.c api.h
	$(CC) $(CFLAGS) runtime.c commands.c -o $@ -ldl

test: all
	python3 tests.py

clean:
	rm -f linked runtime libfirst.so libsecond.so
