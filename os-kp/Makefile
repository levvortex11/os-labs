CXXFLAGS = -std=c++17 -O2 -Wall -Wextra -Werror
dag: main.o config.o graph.o
	$(CXX) $^ -lyaml-cpp -pthread -o $@
main.o config.o graph.o: dag.h
.PHONY: clean test bench
test: dag
	python3 tests.py
bench: dag
	python3 bench.py
clean:
	rm -f dag main.o config.o graph.o
