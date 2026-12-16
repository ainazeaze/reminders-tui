"""Terminal palette and shared layout limits."""

import curses as c
from functools import lru_cache

MIN_WIDTH, MIN_HEIGHT = 48, 12
SPLIT_WIDTH, SPLIT_HEIGHT = 80, 14
PREVIEW_HEIGHT = 19
POLL_MS = 150
ESCAPE_MS = 30

ACCENT, BORDER, SUCCESS, WARNING, ERROR, SECONDARY = range(1, 7)
PALETTE = (c.COLOR_CYAN, c.COLOR_BLUE, c.COLOR_GREEN, c.COLOR_YELLOW, c.COLOR_RED, c.COLOR_MAGENTA)
VIEW_COLORS = {
    "all": ACCENT,
    "today": SUCCESS,
    "scheduled": WARNING,
    "overdue": ERROR,
    "completed": SECONDARY,
}


def initialize():
    colors = [0] * (len(PALETTE) + 1)
    if c.has_colors():
        c.use_default_colors()
        for pair, color in enumerate(PALETTE, 1):
            c.init_pair(pair, color, -1)
            colors[pair] = c.color_pair(pair)
    return colors


@lru_cache(maxsize=128)
def palette_index(hex_color, colors):
    rgb = bytes.fromhex(hex_color)
    if colors >= 256:
        levels = (0, 95, 135, 175, 215, 255)
        indices = [min(range(6), key=lambda i: abs(levels[i] - v)) for v in rgb]
        return 16 + 36 * indices[0] + 6 * indices[1] + indices[2]
    palette = [(255 if i & 1 else 0, 255 if i & 2 else 0, 255 if i & 4 else 0) for i in range(8)]
    return min(range(1, 8), key=lambda i: sum((a - b) ** 2 for a, b in zip(rgb, palette[i])))


def list_ink(app, entry):
    code = entry.get("color")
    if not code or not app.has_colors:
        return ACCENT
    index = palette_index(code, c.COLORS)
    if index not in app.inks:
        pair = len(app.colors)
        if pair >= min(256, c.COLOR_PAIRS):
            return ACCENT
        c.init_pair(pair, index, -1)
        app.colors.append(c.color_pair(pair))
        app.inks[index] = pair
    return app.inks[index]


def prepare_colors(app):
    app.view_colors = VIEW_COLORS.copy()
    for entry in app.data["lists"]:
        app.view_colors[entry["id"]] = list_ink(app, entry)
