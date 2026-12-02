# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Tombstones for every shell command you ran exactly once and never again.

Run: uv run epitaph.py            (10 random tombstones + the graveyard)
     uv run epitaph.py --all      (every single one)
     uv run epitaph.py --check    (self-check)
"""
import argparse
import hashlib
import os
import random
import sys
from datetime import datetime

HISTORY = os.path.expanduser("~/.zsh_history")
SHOW = 10
STONE_WIDTH = 13

# Eulogies keyed by the program name. {prog} is filled in. Unknown programs use GENERIC.
EULOGIES = {
    "brew": ["It installed something you have never opened since.", "Poured one bottle and left the bar."],
    "git": ["It touched one repo and asked for nothing more.", "Committed to one thing, once."],
    "ffmpeg": ["It converted one video and asked for nothing more.", "Its flags were longer than its life."],
    "curl": ["It fetched one URL and was never called again.", "It knocked once. Nobody answered twice."],
    "rm": ["It deleted something. We do not speak of what.", "It took one thing with it."],
    "sudo": ["It had power once. Only once.", "Root, briefly."],
    "cd": ["It went somewhere you never returned to.", "A trip with no souvenirs."],
    "python3": ["It ran one script nobody remembers.", "Interpreted once, understood never."],
    "uv": ["It was fast. It was also forgotten.", "Resolved its dependencies, not its loneliness."],
    "bun": ["It started instantly and ended just as fast.", "Fast, warm, gone."],
    "npm": ["It downloaded half the internet for one run.", "Its node_modules outlived it."],
    "npx": ["Borrowed, run, returned.", "It came from the registry and returned to it."],
    "defaults": ["It changed a setting you cannot find anymore.", "A preference, written in sand."],
    "killall": ["It killed something. Then it died too.", "Lived by the signal, died by the signal."],
    "open": ["It opened a door. You never walked through it again.", "A window, once."],
    "ssh": ["It visited a faraway machine for one evening.", "It held a key to somewhere."],
}
GENERIC = [
    "It did one job and asked for nothing more.",
    "Typed in hope, never in habit.",
    "Nobody remembers what {prog} was for.",
    "It ran once, quietly, and returned 0. Probably.",
    "A typo, or a legend. History does not say.",
    "{prog} came, {prog} ran, {prog} was forgotten.",
    "It lived between two Enter presses.",
    "Survived by an entry in ~/.zsh_history.",
]


def unmetafy(raw):
    """zsh stores some bytes as 0x83 followed by the byte XOR 32. Undo that."""
    out = bytearray()
    i = 0
    while i < len(raw):
        if raw[i] == 0x83 and i + 1 < len(raw):
            out.append(raw[i + 1] ^ 32)
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return out.decode("utf-8", errors="replace")


def parse(text):
    """Turn extended history text into a list of (timestamp, command).

    Lines look like ': 1788883232:0;brew install gh'. A command that spans lines
    ends each unfinished line with a backslash.
    """
    entries = []
    for line in text.split("\n"):
        if line.startswith(": ") and ";" in line:
            header, command = line.split(";", 1)
            stamp = int(header[2:].split(":")[0])
            entries.append([stamp, command])
        elif entries and entries[-1][1].endswith("\\"):
            entries[-1][1] = entries[-1][1][:-1] + "\n" + line
    return [(stamp, command.strip()) for stamp, command in entries if command.strip()]


def the_dead(entries):
    """Commands that appear exactly once, with their timestamp, oldest first."""
    counts = {}
    first_seen = {}
    for stamp, command in entries:
        counts[command] = counts.get(command, 0) + 1
        if command not in first_seen:
            first_seen[command] = stamp
    dead = [(first_seen[c], c) for c in counts if counts[c] == 1]
    dead.sort()
    return dead


def program_name(command):
    words = command.split()
    # Skip leading env assignments like PYTHONUNBUFFERED=1 so the real program is named.
    while words and "=" in words[0] and not words[0].startswith("="):
        words = words[1:]
    if not words:
        return "?"
    return os.path.basename(words[0])


def eulogy(command):
    prog = program_name(command)
    choices = EULOGIES.get(prog, GENERIC)
    # Hash the command so each one keeps the same eulogy between runs.
    index = int(hashlib.md5(command.encode()).hexdigest(), 16) % len(choices)
    return choices[index].format(prog=prog)


def tombstone(stamp, command):
    name = program_name(command)[: STONE_WIDTH - 2]
    date = datetime.fromtimestamp(stamp).strftime("%d %b %y")
    inner = STONE_WIDTH
    stone = [
        "   " + "_" * (inner - 4),
        "  /" + " " * (inner - 4) + "\\",
        " /" + "R.I.P.".center(inner - 2) + "\\",
        "|" + name.center(inner) + "|",
        "|" + date.center(inner) + "|",
        "|" + "_" * inner + "|",
    ]
    shown = command.replace("\n", " ")
    if len(shown) > 60:
        shown = shown[:57] + "..."
    text = ["", "", "", shown, eulogy(command), ""]
    lines = []
    for left, right in zip(stone, text):
        lines.append(left.ljust(inner + 4) + right)
    return "\n".join(lines)


def graveyard(dead):
    """One row per month, one cross per command that died that month."""
    months = {}
    for stamp, command in dead:
        month = datetime.fromtimestamp(stamp).strftime("%Y-%m")
        months[month] = months.get(month, 0) + 1
    rows = ["", "THE GRAVEYARD", ""]
    for month in sorted(months):
        label = datetime.strptime(month, "%Y-%m").strftime("%b %Y")
        count = months[month]
        crosses = "† " * min(count, 30)
        if count > 30:
            crosses += "..."
        rows.append(f"  {label}  {crosses} {count}")
    rows.append("")
    rows.append(f"  {len(dead)} commands lie here. They were each typed once.")
    return "\n".join(rows)


def check():
    text = ": 1:0;ls\n: 2:0;echo a \\\nb\n: 3:0;ls\n: 4:0;FOO=1 ffmpeg -i x\n"
    entries = parse(text)
    assert entries == [(1, "ls"), (2, "echo a \nb"), (3, "ls"), (4, "FOO=1 ffmpeg -i x")], entries
    dead = the_dead(entries)
    assert [c for _, c in dead] == ["echo a \nb", "FOO=1 ffmpeg -i x"], dead
    assert program_name("FOO=1 ffmpeg -i x") == "ffmpeg"
    assert unmetafy(bytes([0x83, ord("a") ^ 32])) == "a"
    assert eulogy("ffmpeg -i a") == eulogy("ffmpeg -i a")
    print("ok")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="show every tombstone")
    parser.add_argument("--check", action="store_true", help="run the self-check")
    args = parser.parse_args()
    if args.check:
        check()
        return

    if not os.path.exists(HISTORY):
        sys.exit(f"No history at {HISTORY}")
    with open(HISTORY, "rb") as f:
        entries = parse(unmetafy(f.read()))
    dead = the_dead(entries)
    if not dead:
        print("Nobody has died. Every command you typed, you typed again.")
        return

    chosen = dead if args.all else sorted(random.sample(dead, min(SHOW, len(dead))))
    for stamp, command in chosen:
        print(tombstone(stamp, command))
        print()
    print(graveyard(dead))


if __name__ == "__main__":
    main()
