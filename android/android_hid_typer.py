#!/usr/bin/env python3
"""
Interactive USB HID (/dev/hidg0) chunk typer for rooted Android devices (Termux).
Types uploader chunks of at most 32 characters and sends double-Enter to submit
the Switch 2 keyboard dialog.

Usage:
  android_hid_typer.py [PATH]

PATH is either build/ONE_ENTRY_PER_LINE.txt from tools/make_sheet.py, or a folder
of numbered .txt chunks. It defaults to ONE_ENTRY_PER_LINE.txt beside this script.

Commands at prompt:
  [Enter]   Send current chunk + double-Enter
  r         Step back to the previous chunk (press Enter to resend it)
  j <num>   Jump to 1-based chunk index (e.g., 'j 45')
  q         Quit
"""

import glob
import os
import stat
import sys
import time

DEVICE = "/dev/hidg0"
DEFAULT_CHUNKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ONE_ENTRY_PER_LINE.txt")
MAX_CHUNK = 32

KEYMAP = {}
for i, ch in enumerate("abcdefghijklmnopqrstuvwxyz"):
    KEYMAP[ch] = (0x00, 0x04 + i)
    KEYMAP[ch.upper()] = (0x02, 0x04 + i)

for i, (d, s) in enumerate(zip("1234567890", "!@#$%^&*()")):
    KEYMAP[d] = (0x00, 0x1E + i)
    KEYMAP[s] = (0x02, 0x1E + i)

for ch, mod, code in [
    (" ", 0x00, 0x2C),
    ("-", 0x00, 0x2D), ("_", 0x02, 0x2D),
    ("=", 0x00, 0x2E), ("+", 0x02, 0x2E),
    ("[", 0x00, 0x2F), ("{", 0x02, 0x2F),
    ("]", 0x00, 0x30), ("}", 0x02, 0x30),
    ("\\", 0x00, 0x31), ("|", 0x02, 0x31),
    (";", 0x00, 0x33), (":", 0x02, 0x33),
    ("'", 0x00, 0x34), ('"', 0x02, 0x34),
    ("`", 0x00, 0x35), ("~", 0x02, 0x35),
    (",", 0x00, 0x36), ("<", 0x02, 0x36),
    (".", 0x00, 0x37), (">", 0x02, 0x37),
    ("/", 0x00, 0x38), ("?", 0x02, 0x38),
]:
    KEYMAP[ch] = (mod, code)

RELEASE = b"\x00\x00\x00\x00\x00\x00\x00\x00"
ENTER = b"\x00\x00\x28\x00\x00\x00\x00\x00"


def load_chunks(path):
    """Return (name, text) pairs, checked in full so nothing bad is half typed."""
    if os.path.isdir(path):
        chunks = []
        for fname in sorted(glob.glob(os.path.join(path, "*.txt"))):
            with open(fname, "r", encoding="utf-8") as f:
                chunks.append((os.path.basename(fname), f.read().rstrip("\r\n")))
    else:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().rstrip("\r\n").split("\n")
        chunks = [(f"entry {n:03d}", line) for n, line in enumerate(lines, 1) if line]

    if not chunks:
        raise ValueError(f"No chunks found in {path}")
    for name, text in chunks:
        if not 1 <= len(text) <= MAX_CHUNK:
            raise ValueError(f"{name} has {len(text)} characters, expected 1 to {MAX_CHUNK}")
        for ch in text:
            if ch not in KEYMAP:
                raise ValueError(f"{name} has an unmapped character: {ch!r}")
    return chunks


def open_device(path):
    """Open the keyboard device, or raise OSError with a message saying what to fix."""
    try:
        fd = os.open(path, os.O_WRONLY)
    except FileNotFoundError:
        raise OSError(f"{path} not found. Turn on the keyboard in your USB gadget app first.") from None
    except PermissionError:
        if os.geteuid() != 0:
            raise OSError(f"No permission to use {path}. Run this script as root, with su -c.") from None
        raise OSError(f"{path} is blocked even for root. SELinux may be the cause.") from None
    if not stat.S_ISCHR(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError(f"{path} is an ordinary file, not a keyboard. Delete it, then turn the gadget off and on.")
    return fd


def press_key(fd, report, delay=0.04):
    try:
        os.write(fd, report)
        time.sleep(delay)
    finally:
        # Also runs on Ctrl+C, so a key is not left held down.
        os.write(fd, RELEASE)
    time.sleep(delay)


def type_text(fd, text, delay=0.04):
    for ch in text:
        mod, code = KEYMAP[ch]
        press_key(fd, bytes([mod, 0x00, code, 0x00, 0x00, 0x00, 0x00, 0x00]), delay)


def submit_dialog(fd):
    time.sleep(0.15)
    press_key(fd, ENTER, delay=0.05)
    time.sleep(0.25)
    press_key(fd, ENTER, delay=0.05)


def run(fd, chunks):
    idx = 0
    while idx < len(chunks):
        name, chunk = chunks[idx]
        cmd = input(
            f"[{idx + 1}/{len(chunks)}] {name} ({len(chunk)}B): {chunk}\n"
            "Open 'Keyboard +' on Switch 2, then press Enter > "
        ).strip()

        if cmd == "q":
            print("Stopped.")
            return
        if cmd == "r":
            if idx > 0:
                idx -= 1
            else:
                print("  Already at the first chunk. Nothing sent.\n")
            continue
        if cmd:
            parts = cmd.split()
            if (len(parts) == 2 and parts[0] == "j" and parts[1].isdecimal()
                    and 1 <= int(parts[1]) <= len(chunks)):
                idx = int(parts[1]) - 1
            else:
                print(f"  Not a command: {cmd!r}. Use Enter, r, j 1-{len(chunks)} or q. Nothing sent.\n")
            continue

        type_text(fd, chunk)
        submit_dialog(fd)
        print(f"  -> Sent & submitted {name}\n")
        idx += 1
    print("Finished!")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_CHUNKS
    try:
        fd = open_device(DEVICE)
    except OSError as error:
        sys.exit(str(error))
    try:
        chunks = load_chunks(path)
    except (OSError, ValueError) as error:
        os.close(fd)
        sys.exit(f"Cannot load chunks: {error}")

    print(f"Loaded {len(chunks)} chunks from {path}.")
    print("Commands: [Enter]=send, r=back one, j <num>=jump, q=quit\n")
    try:
        run(fd, chunks)
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nStopped. Check the console for a partly typed chunk.")
    except OSError as error:
        sys.exit(f"\nUSB write failed: {error}. Check the cable and the console for a partly typed chunk.")
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
