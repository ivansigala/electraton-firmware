# Host tests for nav/: the attitude filter and the INS, on synthetic sensors.
#
#   make -C nav/test          build and run all of them
#   make -C nav/test clean
#
# The filters themselves are built with the warnings the firmware must stay
# clean under, -Wconversion and -Wdouble-promotion included: the M33 FPU is
# single precision, so a stray double is a soft-float call on the target.

CC      ?= gcc
NAV     := ..
STRICT  := -std=c11 -O2 -Wall -Wextra -Wshadow -Wconversion -Wdouble-promotion -Werror
TESTCF  := -std=gnu11 -O2 -Wall -Wextra -I$(NAV)

TESTS   := test_ahrs test_mag test_ins

all: run

ahrs.o: $(NAV)/ahrs.c $(NAV)/ahrs.h
	$(CC) $(STRICT) -c $< -o $@

ins.o: $(NAV)/ins.c $(NAV)/ins.h
	$(CC) $(STRICT) -c $< -o $@

test_ahrs: test_ahrs.c ahrs.o
	$(CC) $(TESTCF) $^ -lm -o $@

test_mag: test_mag.c ahrs.o
	$(CC) $(TESTCF) $^ -lm -o $@

test_ins: test_ins.c ahrs.o ins.o
	$(CC) $(TESTCF) $^ -lm -o $@

run: $(TESTS)
	@set -e; for t in $(TESTS); do echo "==== $$t"; ./$$t; done

clean:
	rm -f $(TESTS) *.o

.PHONY: all run clean
