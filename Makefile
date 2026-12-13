# MAVShield-RT build. "make" = Linux (gcc). "make qnx" = QNX 8.0 (qcc).
MAVLINK  := external/c_library_v2
SRC      := $(wildcard src/*.c)
HDR      := $(wildcard src/*.h)
# -isystem: hide warnings that come from the MAVLink headers, not from our code.
CFLAGS   := -std=gnu11 -O2 -Wall -Wextra -isystem $(MAVLINK)
LINUX_THREADS := -pthread

CC       := gcc
QCC      := qcc
QNX_ARCH := x86_64
QNX_VARIANT := gcc_nto$(QNX_ARCH)

LDLIBS   := -lm
# QNX: sockets and the system logger are separate libraries.
QNX_LIBS := -lsocket -lslog2 -lsecpol
# Temporary files stay inside the project.
export TMPDIR := $(CURDIR)/build/tmp

LINUX_BIN := build/linux/mavshield
QNX_BIN   := build/qnx-$(QNX_ARCH)/mavshield

.PHONY: all linux qnx test clean

all: linux

linux: $(LINUX_BIN)

$(LINUX_BIN): $(SRC) $(HDR)
	@mkdir -p $(@D) $(TMPDIR)
	$(CC) $(CFLAGS) $(LINUX_THREADS) -o $@ $(SRC) $(LDLIBS)

# Needs the QNX SDP environment first: source ~/qnx800/qnxsdp-env.sh
qnx: $(QNX_BIN)

$(QNX_BIN): $(SRC) $(HDR)
	@mkdir -p $(@D) $(TMPDIR)
	$(QCC) -V$(QNX_VARIANT) $(CFLAGS) -o $@ $(SRC) $(QNX_LIBS) $(LDLIBS)

test: linux
	@mkdir -p $(TMPDIR)
	.venv/bin/python -m unittest discover -s tests -v

clean:
	rm -rf build
