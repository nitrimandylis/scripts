# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Running apps as tenants of an apartment block. Most RAM gets the penthouse.

Run: uv run tenants.py           (live, refreshes every few seconds, Ctrl-C to leave)
     uv run tenants.py --once    (one frame)
     uv run tenants.py --check   (self-check)
"""
import argparse
import hashlib
import os
import subprocess
import sys
import time

FLOORS = 12
REFRESH = 3  # seconds
ROOM_WIDTH = 20
NAME_WIDTH = 18

# Complaints by mood. A tenant's mood comes from its CPU and RAM.
COMPLAINTS = {
    "rave": ["Hosting a rave again.", "The ceiling is shaking.", "Running the blender at 3am.", "Says it is 'just compiling'."],
    "hoarder": ["Refuses to throw anything away.", "Rooms full of tabs, floor to ceiling.", "Asked for a bigger storage unit.", "Claims all of it is important."],
    "busy": ["Always on the phone.", "Typing loudly through the wall.", "Got a delivery every few seconds."],
    "ghost": ["Hasn't been seen in weeks.", "Pays rent, never home.", "The lights are on but nobody is.", "Mail piling up at the door."],
    "quiet": ["Model tenant. Suspiciously so.", "Waters the plants in the lobby.", "Keeps to itself.", "Complains about everyone else."],
}


def app_name(command):
    """'/Applications/Zen.app/Contents/MacOS/zen' -> 'Zen'. Helpers fold into their app."""
    if ".app/" in command:
        before = command.split(".app/")[0]
        return os.path.basename(before)
    return os.path.basename(command.strip()) or "?"


def read_processes():
    """Ask ps for every process, then add up CPU and RAM per app."""
    output = subprocess.run(["ps", "-Axo", "pcpu=,rss=,comm="], capture_output=True, text=True).stdout
    apps = {}
    for line in output.splitlines():
        parts = line.split(None, 2)
        if len(parts) < 3:
            continue
        cpu, rss_kb, command = float(parts[0]), int(parts[1]), parts[2]
        name = app_name(command)
        if name not in apps:
            apps[name] = {"name": name, "cpu": 0.0, "ram": 0, "count": 0}
        apps[name]["cpu"] += cpu
        apps[name]["ram"] += rss_kb * 1024
        apps[name]["count"] += 1
    return list(apps.values())


def total_ram():
    output = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout
    return int(output.strip())


def mood(tenant, biggest_ram):
    if tenant["cpu"] > 40:
        return "rave"
    if tenant["ram"] > biggest_ram * 0.5:
        return "hoarder"
    if tenant["cpu"] > 5:
        return "busy"
    if tenant["cpu"] < 0.1:
        return "ghost"
    return "quiet"


def complaint(tenant, biggest_ram):
    choices = COMPLAINTS[mood(tenant, biggest_ram)]
    # Same tenant, same mood, same complaint, so the screen does not flicker between jokes.
    index = int(hashlib.md5(tenant["name"].encode()).hexdigest(), 16) % len(choices)
    return choices[index]


def gb(size):
    return f"{size / 1024**3:.1f} GB" if size >= 1024**3 else f"{size / 1024**2:.0f} MB"


def building(apps, memory):
    tenants = sorted(apps, key=lambda a: a["ram"], reverse=True)[:FLOORS]
    biggest = tenants[0]["ram"]
    rows = []
    for position, tenant in enumerate(tenants):
        floor = "PH" if position == 0 else str(FLOORS - position)
        room = max(1, round(ROOM_WIDTH * tenant["ram"] / biggest))
        room_bar = "█" * room + "·" * (ROOM_WIDTH - room)
        noise = "♪" * min(4, int(tenant["cpu"] // 10))
        name = tenant["name"][:NAME_WIDTH].ljust(NAME_WIDTH)
        rows.append((f"| {floor:>2} | {name} {room_bar} {gb(tenant['ram']):>8} {noise:<4}|", complaint(tenant, biggest)))
    # Every floor is the same width, so the roof and lobby are built to match it.
    inner = len(rows[0][0]) - 2
    door = "▯ LOBBY ▯"
    left = (inner - len(door)) // 2
    lines = []
    lines.append("    " + "_" * (inner - 2))
    lines.append("   /" + "THE RANDOM ACCESS ARMS".center(inner - 2) + "\\")
    lines.append("  /" + "_" * inner + "\\")
    for row, words in rows:
        lines.append("  " + row + "  " + words)
    lines.append("  |" + "_" * left + door + "_" * (inner - left - len(door)) + "|")
    used = sum(a["ram"] for a in apps)
    others = len(apps) - len(tenants)
    lines.append("")
    lines.append(f"  Rent collected: {gb(used)} of {gb(memory)}. {others} more tenants live in the basement.")
    return "\n".join(lines)


def check():
    assert app_name("/Applications/Zen.app/Contents/MacOS/zen") == "Zen"
    assert app_name("/System/Library/Frameworks/WebKit.framework/Versions/A/XPCServices/com.apple.WebKit.WebContent.xpc/Contents/MacOS/com.apple.WebKit.WebContent") == "com.apple.WebKit.WebContent"
    assert app_name("/usr/sbin/cfprefsd") == "cfprefsd"
    big = {"name": "a", "cpu": 0.0, "ram": 100}
    assert mood({"name": "b", "cpu": 80.0, "ram": 1}, 100) == "rave"
    assert mood(big, 100) == "hoarder"
    assert mood({"name": "c", "cpu": 0.0, "ram": 1}, 100) == "ghost"
    print("ok")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--once", action="store_true", help="draw one frame and exit")
    parser.add_argument("--check", action="store_true", help="run the self-check")
    args = parser.parse_args()
    if args.check:
        check()
        return

    memory = total_ram()
    if args.once or not sys.stdout.isatty():
        print(building(read_processes(), memory))
        return
    try:
        while True:
            frame = building(read_processes(), memory)
            # Clear the screen and move to the top before each frame.
            sys.stdout.write("\033[2J\033[H" + frame + "\n\n  Ctrl-C to leave the building.\n")
            sys.stdout.flush()
            time.sleep(REFRESH)
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
