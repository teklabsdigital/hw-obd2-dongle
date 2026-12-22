#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Send ELM327 commands to can_diagnostics over USB and show the answers. macOS, standard library only.
usage: ask.py <port> <command> ...        example: ask.py /dev/cu.usbmodem12401 ATSP6 0100 0902
Lines that start with "CAN" come from the driver, the rest is what an app would get.
"""
import os
import select
import sys
import termios
import time

fd = os.open(sys.argv[1], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
a = termios.tcgetattr(fd)
a[0] = a[1] = a[3] = 0
a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
termios.tcsetattr(fd, termios.TCSANOW, a)


def answer(seconds):
    """Everything up to the prompt, or up to the time limit."""
    data, end = b"", time.time() + seconds
    while time.time() < end and not data.endswith(b">"):
        if select.select([fd], [], [], 0.05)[0]:
            data += os.read(fd, 4096)
    return data.decode("utf-8", "replace")


answer(0.3)  # left over from before
os.write(fd, b"ATE0\r")
answer(3)
silent = 0
for command in sys.argv[2:]:
    start = time.time()
    os.write(fd, command.encode() + b"\r")
    text = answer(20)
    silent += not text.endswith(">")
    lines = [s for s in text.rstrip(">").replace("\r", "\n").split("\n") if s.strip()]
    print("%-10s %4d ms  %s" % (command, (time.time() - start) * 1000, "\n                    ".join(lines)))
    if not text.endswith(">"):
        print("                    no prompt came")
sys.exit(1 if silent else 0)
