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


# Foreground, background, then the six roles in PALETTE order.
THEMES = {
    "catppuccin": ("cdd6f4", "1e1e2e", "cba6f7", "7f849c", "a6e3a1", "f9e2af", "f38ba8", "89dceb"),
    "gruvbox": ("ebdbb2", "282828", "fabd2f", "928374", "b8bb26", "fe8019", "fb4934", "83a598"),
    "tokyo-night": ("c0caf5", "1a1b26", "7aa2f7", "737aa2", "9ece6a", "e0af68", "f7768e", "bb9af7"),
    "nord": ("eceff4", "2e3440", "88c0d0", "72839f", "a3be8c", "ebcb8b", "bf616a", "b48ead"),
}
THEME_NAMES = ("default", *THEMES)


def initialize(screen, name="default"):
    colors = [0] * (len(PALETTE) + 1)
    if not c.has_colors():
        return colors, -1
    c.use_default_colors()
    background = -1
    palette = PALETTE
    if name != "default":
        fg, bg, *roles = THEMES[name]
        if c.COLORS >= 256:
            background = palette_index(bg, c.COLORS)
            text_pair = len(colors)
            c.init_pair(text_pair, palette_index(fg, c.COLORS), background)
            colors[0] = c.color_pair(text_pair)
            screen.bkgd(" ", colors[0])
            colors.append(0)  # Reserve the text pair before allocating native list colors.
            palette = tuple(palette_index(code, c.COLORS) for code in roles)
        else:
            palette = {
                "catppuccin": (5, 4, 2, 3, 1, 6),
                "gruvbox": (3, 7, 2, 3, 1, 6),
                "tokyo-night": (4, 6, 2, 3, 1, 5),
                "nord": (6, 7, 2, 3, 1, 4),
            }[name]
    for pair, color in enumerate(palette, 1):
        c.init_pair(pair, color, background)
        colors[pair] = c.color_pair(pair)
    return colors, background


@lru_cache(maxsize=128)
def palette_index(hex_color, colors):
    rgb = bytes.fromhex(hex_color)
    if colors >= 256:
        levels = (0, 95, 135, 175, 215, 255)
        indices = [min(range(6), key=lambda i: abs(levels[i] - v)) for v in rgb]
        cube = 16 + 36 * indices[0] + 6 * indices[1] + indices[2]
        gray = max(0, min(23, round((sum(rgb) / 3 - 8) / 10)))
        cube_distance = sum((v - levels[i]) ** 2 for v, i in zip(rgb, indices))
        gray_distance = sum((v - (8 + 10 * gray)) ** 2 for v in rgb)
        return 232 + gray if gray_distance < cube_distance else cube
    palette = [(255 if i & 1 else 0, 255 if i & 2 else 0, 255 if i & 4 else 0) for i in range(8)]
    return min(range(1, 8), key=lambda i: sum((a - b) ** 2 for a, b in zip(rgb, palette[i])))


def list_ink(app, entry):
    code = entry.get("color")
    if not code or not app.has_colors:
        return ACCENT
    index = palette_index(code, c.COLORS)
    if index == app.background:
        return ACCENT
    if index not in app.inks:
        pair = len(app.colors)
        if pair >= min(256, c.COLOR_PAIRS):
            return ACCENT
        c.init_pair(pair, index, app.background)
        app.colors.append(c.color_pair(pair))
        app.inks[index] = pair
    return app.inks[index]


def prepare_colors(app):
    app.view_colors = VIEW_COLORS.copy()
    for entry in app.data["lists"]:
        app.view_colors[entry["id"]] = list_ink(app, entry)
