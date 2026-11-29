# Host test for main/wheel_calc.c: make -C test_host
CFLAGS = -std=gnu11 -O2 -Wall -Wextra -Werror -I../main -I../../../ecu_firmware/vtx/mavlink_vtx/comms

test_wheel_calc: test_wheel_calc.c ../main/wheel_calc.c ../main/wheel_calc.h
	$(CC) $(CFLAGS) -o $@ test_wheel_calc.c ../main/wheel_calc.c -lm
	./$@

clean:
	rm -f test_wheel_calc

.PHONY: clean
