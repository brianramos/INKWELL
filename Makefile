# INKWELL build. OWNER: core. Teams append their sources to their own
# *_SRC variable only (one line each), never to another team's.
CC      = gcc
CFLAGS  ?= -O3 -march=native -fPIC -fopenmp -std=c11 -D_DEFAULT_SOURCE \
           -Wall -Wextra -Wno-unused-parameter -Wno-misleading-indentation
LDFLAGS ?= -shared -fopenmp -lm

CORE_SRC  = src/iw_core.c src/iw_footprint.c src/iw_tools.c src/iw_stroke.c src/iw_shade.c
PAPER_SRC = src/iw_paper.c                      # Team B
FLUID_SRC = src/iw_fluid.c src/iw_optics.c src/iw_coats.c      # Team C
NIB_SRC   = src/iw_nib.c                        # Team D
OTHER_SRC = src/iw_brush.c src/iw_felt.c src/iw_ball.c   # Team E
SRC  = $(CORE_SRC) $(PAPER_SRC) $(FLUID_SRC) $(NIB_SRC) $(OTHER_SRC)
OBJ  = $(patsubst src/%.c,build/%.o,$(SRC))
HDRS = $(wildcard src/*.h)

lib/libinkwell.so: $(OBJ)
	@mkdir -p lib
	$(CC) -o $@.tmp $(OBJ) $(LDFLAGS) && mv -f $@.tmp $@   # atomic: running renders keep the old one

build/%.o: src/%.c $(HDRS)
	@mkdir -p build
	$(CC) $(CFLAGS) -c $< -o $@

.PHONY: test test-all hello clean
test: lib/libinkwell.so
	INKWELL_PROVIDENCE=fixed INKWELL_NO_LOCK=1 INKWELL_QUALITY=final OMP_NUM_THREADS=2 python3 -m pytest -q -m "not slow" tests

test-all: lib/libinkwell.so
	INKWELL_PROVIDENCE=fixed INKWELL_NO_LOCK=1 INKWELL_QUALITY=final OMP_NUM_THREADS=2 python3 -m pytest -q tests

hello: lib/libinkwell.so
	python3 -m inkwell render examples/hello.nib -o out/hello.png

clean:
	rm -rf build lib/libinkwell.so
