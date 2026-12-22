#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Log the dongle's USB console, and send it keys. Survives restarts. macOS, standard library only.
usage: console.py <port> <log file> <seconds> [key[@seconds] ...]     example: p@2 opens pairing after 2 s
"""
import os
import select
import sys
import termios
import time


def open_port(path):
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    a = termios.tcgetattr(fd)
    a[0] = a[1] = a[3] = 0
    a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
    termios.tcsetattr(fd, termios.TCSANOW, a)
    return fd


port, log_name, seconds = sys.argv[1], sys.argv[2], float(sys.argv[3])
keys = sorted((float(k.partition("@")[2] or 0), k[0]) for k in sys.argv[4:])
start, fd, begin = time.time(), None, True
with open(log_name, "w", buffering=1) as log:
    while time.time() - start < seconds:
        now = time.time() - start
        try:
            if fd is None:
                fd = open_port(port)
            if keys and now >= keys[0][0]:
                os.write(fd, keys[0][1].encode())
                log.write("\n[%.2f] key %s\n" % (now, keys.pop(0)[1]))
            if select.select([fd], [], [], 0.05)[0]:
                data = os.read(fd, 4096)
                if not data:
                    raise OSError("closed")
                for piece in data.decode("utf-8", "replace").replace("\r", "").splitlines(True):
                    log.write(("[%.2f] " % (time.time() - start) if begin else "") + piece)
                    begin = piece.endswith("\n")
        except (OSError, termios.error):
            if fd is not None:
                log.write("\n[%.2f] port lost\n" % now)
                os.close(fd)
                fd = None
            time.sleep(0.02)
