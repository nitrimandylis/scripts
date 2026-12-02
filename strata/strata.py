# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""A folder as a geological cross-section: one layer per month, fossils for the biggest files.

Run: uv run strata.py                (~/Downloads)
     uv run strata.py ~/Archive      (any folder, read recursively)
     uv run strata.py --check        (self-check)
"""
import argparse
import math
import os
import sys
from datetime import datetime

WIDTH = 56
FOSSILS = 3
MAX_FILES = 50000  # stop walking after this many, so pointing it at ~ does not hang

# Rock type per file extension. Anything not listed is clay.
ROCKS = {
    "shale": {".pdf", ".doc", ".docx", ".txt", ".md", ".pages", ".rtf", ".epub", ".pptx", ".key", ".xlsx", ".csv"},
    "sandstone": {".jpg", ".jpeg", ".png", ".heic", ".gif", ".webp", ".svg", ".tiff"},
    "granite": {".mov", ".mp4", ".mkv", ".webm", ".avi"},
    "limestone": {".zip", ".dmg", ".pkg", ".tar", ".gz", ".rar", ".7z", ".iso"},
    "obsidian": {".mp3", ".wav", ".m4a", ".flac", ".aiff"},
}
# The repeating pattern that draws each rock, and its ANSI 256 colour.
TEXTURE = {
    "shale": ("- -- --- ", 245),
    "sandstone": (". : .. ", 179),
    "granite": ("+ x ", 174),
    "limestone": ("=#", 152),
    "obsidian": ("▓▒", 97),
    "clay": ("~ ", 137),
}
FOSSIL_GLYPH = "@"


def rock_of(path):
    ext = os.path.splitext(path)[1].lower()
    for rock, extensions in ROCKS.items():
        if ext in extensions:
            return rock
    return "clay"


def human(size):
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def short(path):
    """Parent folder plus file name, so two fossils with the same name can be told apart."""
    parent = os.path.basename(os.path.dirname(path))
    return os.path.join(parent, os.path.basename(path))[-40:]


def collect(folder):
    """Every non-hidden file under folder as (path, size, mtime)."""
    files = []
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in names:
            if name.startswith("."):
                continue
            path = os.path.join(root, name)
            try:
                info = os.stat(path)
            except OSError:
                continue
            files.append((path, info.st_size, info.st_mtime))
            if len(files) >= MAX_FILES:
                return files
    return files


def layers(files):
    """Group files by month. Returns a list of dicts, newest month first (the surface)."""
    by_month = {}
    for path, size, mtime in files:
        month = datetime.fromtimestamp(mtime).strftime("%Y-%m")
        by_month.setdefault(month, []).append((path, size))
    result = []
    for month in sorted(by_month, reverse=True):
        group = by_month[month]
        # The rock is whichever type holds the most bytes this month.
        bytes_per_rock = {}
        for path, size in group:
            rock = rock_of(path)
            bytes_per_rock[rock] = bytes_per_rock.get(rock, 0) + size
        rock = max(bytes_per_rock, key=bytes_per_rock.get)
        total = sum(size for _, size in group)
        # Thickness grows with the log of the bytes, so one huge month does not bury the rest.
        thickness = max(1, min(5, int(math.log10(total + 1)) - 4))
        result.append({"month": month, "files": group, "rock": rock, "bytes": total, "thickness": thickness})
    return result


def paint(text, colour, use_colour):
    if not use_colour:
        return text
    return f"\033[38;5;{colour}m{text}\033[0m"


def draw(strata, fossils, use_colour):
    fossil_paths = {path for path, _ in fossils}
    lines = []
    lines.append("  " + "^" * 3 + " surface " + "^" * (WIDTH - 12))
    for depth, layer in enumerate(strata):
        pattern, colour = TEXTURE[layer["rock"]]
        label = datetime.strptime(layer["month"], "%Y-%m").strftime("%b %Y")
        in_this_layer = [(p, s) for p, s in layer["files"] if p in fossil_paths]
        for row in range(layer["thickness"]):
            # Shift the pattern each row so the rock does not look like stripes.
            offset = (depth + row) % len(pattern)
            band = (pattern * (WIDTH // len(pattern) + 2))[offset : offset + WIDTH]
            note = ""
            if row == 0:
                note = f"  {label}  {layer['rock']}, {len(layer['files'])} files, {human(layer['bytes'])}"
            if row < len(in_this_layer):
                path, size = in_this_layer[row]
                spot = (sum(path.encode()) % (WIDTH - 4)) + 2  # stable between runs, unlike hash()
                band = band[:spot] + FOSSIL_GLYPH + band[spot + 1 :]
                note += f"   {FOSSIL_GLYPH} fossil: {short(path)} ({human(size)})"
            lines.append("  " + paint(band, colour, use_colour) + note)
    lines.append("  " + "█" * WIDTH + "  bedrock")
    return "\n".join(lines)


def report(folder, files, strata, fossils):
    total = sum(size for _, size, _ in files)
    rock_bytes = {}
    for layer in strata:
        rock_bytes[layer["rock"]] = rock_bytes.get(layer["rock"], 0) + layer["bytes"]
    dominant = max(rock_bytes, key=rock_bytes.get)
    oldest = datetime.strptime(strata[-1]["month"], "%Y-%m").strftime("%B %Y")
    biggest_path, biggest_size = fossils[0]
    lines = [
        "",
        "SOIL SAMPLE REPORT",
        f"  site            {folder}",
        f"  layers          {len(strata)} months, {len(files)} files, {human(total)}",
        f"  dominant rock   {dominant}",
        f"  deepest layer   {oldest}",
        f"  largest fossil  {short(biggest_path)} ({human(biggest_size)})",
    ]
    if len(strata) > 12:
        lines.append("  verdict         ancient site. Consider an excavation.")
    elif total > 5 * 1024**3:
        lines.append("  verdict         heavy sediment. Something big is buried here.")
    else:
        lines.append("  verdict         young, shallow soil. Nothing to dig up.")
    return "\n".join(lines)


def check():
    assert rock_of("a/b/Exam.PDF") == "shale"
    assert rock_of("x.heic") == "sandstone"
    assert rock_of("x.unknown") == "clay"
    jan = datetime(2026, 1, 15).timestamp()
    mar = datetime(2026, 3, 15).timestamp()
    files = [("a.pdf", 100, jan), ("b.mov", 5000, jan), ("c.zip", 10, mar)]
    result = layers(files)
    assert [l["month"] for l in result] == ["2026-03", "2026-01"], result
    assert result[1]["rock"] == "granite" and result[1]["bytes"] == 5100
    assert human(1536) == "1.5 KB"
    print("ok")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", nargs="?", default="~/Downloads")
    parser.add_argument("--check", action="store_true", help="run the self-check")
    args = parser.parse_args()
    if args.check:
        check()
        return

    folder = os.path.expanduser(args.folder)
    if not os.path.isdir(folder):
        sys.exit(f"Not a folder: {folder}")
    files = collect(folder)
    if not files:
        print("Barren ground. No files, no history.")
        return
    strata = layers(files)
    biggest = sorted(files, key=lambda f: f[1], reverse=True)[:FOSSILS]
    fossils = [(path, size) for path, size, _ in biggest]
    print(draw(strata, fossils, sys.stdout.isatty()))
    print(report(folder, files, strata, fossils))


if __name__ == "__main__":
    main()
