CC_X86 := qcc -Vgcc_ntox86_64
CC_ARM := qcc -Vgcc_ntoaarch64le
CFLAGS := -Wall -Wextra -O2 -std=c11

.PHONY: all qnx-x86_64 qnx-aarch64 clean

all: qnx-x86_64

qnx-x86_64:
	mkdir -p build
	$(CC_X86) $(CFLAGS) -o build/qnxpulse_resmgr src/qnxpulse_resmgr.c
	$(CC_X86) $(CFLAGS) -o build/qnxpulse_probe src/qnxpulse_probe.c

qnx-aarch64:
	mkdir -p build
	$(CC_ARM) $(CFLAGS) -o build/qnxpulse_resmgr src/qnxpulse_resmgr.c
	$(CC_ARM) $(CFLAGS) -o build/qnxpulse_probe src/qnxpulse_probe.c

clean:
	rm -rf build
