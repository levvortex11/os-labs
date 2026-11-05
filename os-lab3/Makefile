CC = gcc
CFLAGS = -std=c11 -O2 -fno-builtin -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror
LDLIBS = -pthread -lrt

.PHONY: all clean test sanitize
all: parent child

parent: parent.c common.h ipc.h
	$(CC) $(CFLAGS) parent.c -o parent $(LDLIBS)

child: child.c common.h ipc.h parser.h
	$(CC) $(CFLAGS) child.c -o child $(LDLIBS)

test: all
	python3 tests/test_lab.py

sanitize:
	sh tools/check_sanitizers.sh

clean:
	rm -f parent child
