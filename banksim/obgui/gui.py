"""The Tkinter screens. One window; each screen replaces the last.

Tk has no rounded corners, shadows or gradients, so the first half of this file draws
them on canvases (Card, Button, pills, the balance card, the credit card, the chart).
The second half builds the screens out of those pieces and calls Bank for everything.
"""

import math
import tkinter as tk
import tkinter.font as tkfont
from datetime import date, datetime
from functools import lru_cache
from tkinter import messagebox, ttk

from .bank import CARD_GRACE_DAYS, CARD_LIMIT, LOAN_MAX, LOAN_MIN, LOAN_YEARS, Bank, loan_cost
from .money import BankError, fmt, fmt_date, parse_amount

# ------------------------------------------------------------------- design tokens

BG = "#f4f6fb"
SURFACE = "#ffffff"
INK = "#0f172a"
MUTED = "#64748b"
SUBTLE = "#94a3b8"
LINE = "#e5e9f2"
NAVY = "#0b1530"
NAVY_2 = "#17244d"
NAVY_HOVER = "#111d40"
NAVY_TEXT = "#a9b3cf"
INDIGO = "#4f46e5"
INDIGO_DARK = "#4338ca"
INDIGO_SOFT = "#eef0ff"
VIOLET = "#7c3aed"
TEAL = "#0ea5a4"
GOLD = "#f5c451"
GOOD = "#059669"
GOOD_SOFT = "#e6f6ef"
BAD = "#dc2626"
BAD_SOFT = "#fdecec"
NEUTRAL_SOFT = "#f1f5f9"

HERO_GRADIENT = ["#1e1b4b", "#3730a3", "#6d28d9"]
BRAND_GRADIENT = [NAVY, "#141f4f", "#2e2a8a"]
CARD_GRADIENT = ["#4338ca", "#6d28d9", "#9333ea"]
ACCOUNT_COLORS = {"savings": INDIGO, "card": VIOLET, "loan": TEAL}
ACCOUNT_NAMES = {"savings": "Savings", "card": "Credit card", "loan": "Loan"}

FAMILY = "Helvetica"  # replaced by the system font once Tk starts
MONO = "Courier"


def font(size: int, weight: str = "normal"):
    return (FAMILY, size, weight)


@lru_cache(maxsize=1024)
def measure(text: str, size: int, weight: str = "normal") -> int:
    return tkfont.Font(family=FAMILY, size=size, weight=weight).measure(text)


def short(cents: int) -> str:
    """Compact amount for chart labels: 1030400 -> '10.3k'."""
    units = cents / 100
    if abs(units) >= 1_000_000:
        return f"{units / 1_000_000:.1f}M"
    if abs(units) >= 1_000:
        return f"{units / 1_000:.1f}k"
    return f"{units:.0f}"


def setup_style(root: tk.Tk):
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(
        "TEntry",
        padding=(12, 10),
        fieldbackground=SURFACE,
        foreground=INK,
        bordercolor=LINE,
        lightcolor=LINE,
        darkcolor=LINE,
        insertcolor=INK,
    )
    s.map("TEntry", bordercolor=[("focus", INDIGO)], lightcolor=[("focus", INDIGO)])


# ------------------------------------------------------------------- drawing helpers


def round_rect(canvas, x1, y1, x2, y2, r, **kw):
    """A rounded rectangle, from a smoothed polygon with doubled straight-edge points."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [
        x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1,
        x2, y1 + r, x2, y1 + r, x2, y2 - r, x2, y2 - r, x2, y2,
        x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2,
        x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1,
    ]  # fmt: skip
    return canvas.create_polygon(pts, smooth=True, **kw)


def mix(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i : i + 2], 16) for i in (1, 3, 5)]
    return "#{:02x}{:02x}{:02x}".format(
        *(round(x + (y - x) * t) for x, y in zip(a, b, strict=True))
    )


def stop(colors: list[str], t: float) -> str:
    """Colour at position t (0 to 1) along a gradient of evenly spaced colours."""
    t = min(max(t, 0), 1) * (len(colors) - 1)
    i = min(int(t), len(colors) - 2)
    return mix(colors[i], colors[i + 1], t - i)


def gradient(canvas, x1, y1, x2, y2, colors, vertical=False):
    span = int(y2 - y1) if vertical else int(x2 - x1)
    for i in range(0, span, 2):
        color = stop(colors, i / max(span - 1, 1))
        if vertical:
            canvas.create_rectangle(x1, y1 + i, x2, y1 + i + 2, fill=color, width=0)
        else:
            canvas.create_rectangle(x1 + i, y1, x1 + i + 2, y2, fill=color, width=0)


def round_corners(canvas, x1, y1, x2, y2, r, behind):
    """Tk can't clip, so round a drawn rectangle by painting over its corners in the
    colours behind them: top-left, top-right, bottom-right, bottom-left."""
    corners = [
        (x1 + r, y1 + r, x1, y1, 90),
        (x2 - r, y1 + r, x2, y1, 0),
        (x2 - r, y2 - r, x2, y2, 270),
        (x1 + r, y2 - r, x1, y2, 180),
    ]
    for (cx, cy, vx, vy, start), color in zip(corners, behind, strict=True):
        pts = [vx, vy]
        for k in range(17):
            a = math.radians(start + 90 * k / 16)
            pts += [cx + r * math.cos(a), cy - r * math.sin(a)]
        canvas.create_polygon(pts, fill=color, outline=color)


def draw_logo(canvas, x, y, size, behind):
    gradient(canvas, x, y, x + size, y + size, [INDIGO, VIOLET])
    round_corners(canvas, x, y, x + size, y + size, size * 0.28, [behind] * 4)
    inset = size * 0.27
    canvas.create_oval(
        x + inset, y + inset, x + size - inset, y + size - inset, outline="white", width=3
    )
    d, gx, gy = size * 0.14, x + size * 0.6, y + size * 0.18
    canvas.create_oval(gx, gy, gx + d, gy + d, fill=GOLD, outline=GOLD)


def draw_card(canvas, x, y, holder, last4, expiry, behind, w=340, h=214):
    """A credit card graphic. The number is masked; only the last four digits show."""
    gradient(canvas, x, y, x + w, y + h, CARD_GRADIENT)
    for left, shade in [(0.52, 0.10), (0.68, 0.06)]:  # soft light bands, inside the edges
        band = mix(CARD_GRADIENT[1], "#ffffff", shade)
        top, bottom = x + w * left, x + w * (left - 0.3)
        canvas.create_polygon(top, y, top + 30, y, bottom + 30, y + h, bottom, y + h,
                              fill=band, outline=band)  # fmt: skip
    round_corners(canvas, x, y, x + w, y + h, 18, behind)
    canvas.create_text(
        x + 24, y + 30, text="OBGUI", anchor="w", fill="white", font=font(17, "bold")
    )
    canvas.create_text(x + w - 24, y + 30, text="CREDIT", anchor="e", fill="#ddd8ff",
                       font=font(11, "bold"))  # fmt: skip
    cx, cy = x + 26, y + 70  # chip
    round_rect(canvas, cx, cy, cx + 46, cy + 34, 7, fill=GOLD, outline="#d9a93a")
    for dy in (11, 23):
        canvas.create_line(cx, cy + dy, cx + 46, cy + dy, fill="#d9a93a")
    for dx in (18, 28):
        canvas.create_line(cx + dx, cy, cx + dx, cy + 34, fill="#d9a93a")
    for i in range(3):  # contactless waves
        rr = 7 + i * 6
        canvas.create_arc(cx + 62 - rr, cy + 17 - rr, cx + 62 + rr, cy + 17 + rr,
                          start=-50, extent=100, style="arc", outline="white", width=2)  # fmt: skip
    canvas.create_text(x + 24, y + 140, text=f"••••  ••••  ••••  {last4}", anchor="w",
                       fill="white", font=(MONO, 16, "bold"))  # fmt: skip
    canvas.create_text(x + 24, y + 186, text=holder.upper(), anchor="w", fill="white",
                       font=font(13, "bold"))  # fmt: skip
    canvas.create_text(x + w - 24, y + 172, text="VALID THRU", anchor="e", fill="#ddd8ff",
                       font=font(8, "bold"))  # fmt: skip
    canvas.create_text(x + w - 24, y + 188, text=expiry, anchor="e", fill="white",
                       font=font(13, "bold"))  # fmt: skip


def canvas_button(canvas, x, y, text, command, fill, fg, hover, tag):
    """A pill button drawn straight onto a canvas, right-aligned at (x, y). Returns its width."""
    w, h = measure(text, 13, "bold") + 36, 38
    shape = round_rect(canvas, x - w, y, x, y + h, h / 2, fill=fill, outline=fill, tags=(tag,))
    canvas.create_text(x - w / 2, y + h / 2, text=text, fill=fg, font=font(13, "bold"), tags=(tag,))

    def paint(color, cursor):
        canvas.itemconfigure(shape, fill=color, outline=color)
        canvas.configure(cursor=cursor)

    canvas.tag_bind(tag, "<Enter>", lambda _: paint(hover, "hand2"))
    canvas.tag_bind(tag, "<Leave>", lambda _: paint(fill, ""))
    canvas.tag_bind(tag, "<ButtonRelease-1>", lambda _: command())
    return w


# ------------------------------------------------------------------- widgets


def label(parent, text, size=14, weight="normal", fg=INK, wrap=0, **kw):
    """A line of text. With wrap, lines break at wrap pixels, or sooner if the label is
    narrower (a narrow window), so text is never cut off at the edge."""
    w = tk.Label(parent, text=text, font=font(size, weight), fg=fg, bg=parent.cget("bg"),
                 anchor="w", justify="left", wraplength=wrap, **kw)  # fmt: skip
    if wrap:
        inset = 2 * (int(w.cget("bd")) + int(w.cget("highlightthickness")) + int(w.cget("padx")))
        w.bind("<Configure>", lambda e: w.configure(wraplength=min(wrap, max(1, e.width - inset))))
    return w


def pill(parent, text, fg, bg, outline=None, size=12):
    w, h = measure(text, size, "bold") + 26, 28
    c = tk.Canvas(parent, width=w, height=h, bg=parent.cget("bg"), highlightthickness=0)
    round_rect(c, 1, 1, w - 1, h - 1, h / 2, fill=bg, outline=outline or bg)
    c.create_text(w / 2, h / 2, text=text, fill=fg, font=font(size, "bold"))
    return c


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def clickable(widget, command):
    widget.configure(cursor="hand2")
    widget.bind("<Button-1>", lambda _: command())
    for child in widget.winfo_children():
        clickable(child, command)


class Card(tk.Canvas):
    """A white panel with rounded corners and a soft shadow. Put widgets in .body."""

    SHADOW = 6

    def __init__(self, parent, padding=24, radius=18):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, bd=0, height=10)
        self.padding, self.radius = padding, radius
        self.body = tk.Frame(self, bg=SURFACE)
        self.window = self.create_window(padding, padding, window=self.body, anchor="nw")
        self.bind("<Configure>", self.redraw)
        self.body.bind("<Configure>", self.fit)

    def fit(self, _event=None):
        self.configure(
            width=self.body.winfo_reqwidth() + 2 * self.padding,
            height=self.body.winfo_reqheight() + 2 * self.padding + self.SHADOW,
        )

    def redraw(self, _event=None):
        w, h, s, r = self.winfo_width(), self.winfo_height(), self.SHADOW, self.radius
        self.delete("frame")
        round_rect(self, 2, s, w - 2, h - 1, r, fill="#e9edf5", outline="", tags="frame")
        round_rect(self, 1, 3, w - 1, h - s + 2, r, fill="#e2e7f0", outline="", tags="frame")
        round_rect(self, 0, 0, w - 1, h - s, r, fill=SURFACE, outline=LINE, tags="frame")
        self.tag_lower("frame")
        self.itemconfigure(self.window, width=max(1, w - 2 * self.padding))


class Button(tk.Canvas):
    """A rounded pill button."""

    STYLES = {  # fill, hover fill, text colour, border (None: the parent's background)
        "primary": (INDIGO, INDIGO_DARK, "white", INDIGO),
        "secondary": (SURFACE, NEUTRAL_SOFT, INK, LINE),
        "ghost": (None, INDIGO_SOFT, INDIGO, None),
        "dark": (NAVY_2, "#22336a", "white", NAVY_2),
    }

    def __init__(self, parent, text, command, style="primary", width=None, height=44, size=14):
        self.outer = parent.cget("bg")
        width = width or measure(text, size, "bold") + 44
        super().__init__(parent, width=width, height=height, bg=self.outer, highlightthickness=0,
                         bd=0, cursor="hand2")  # fmt: skip
        self.text, self.command, self.size, self.hover = text, command, size, False
        self.set_style(style)
        self.bind("<Configure>", lambda _: self.draw())
        self.bind("<Enter>", lambda _: self.set_hover(True))
        self.bind("<Leave>", lambda _: self.set_hover(False))
        self.bind("<ButtonRelease-1>", self.click)

    def set_style(self, style):
        fill, self.hover_fill, self.fg, border = self.STYLES[style]
        self.fill = fill or self.outer
        self.border = border or self.fill
        self.draw()

    def set_hover(self, on):
        self.hover = on
        self.draw()

    def draw(self):
        self.delete("all")
        w = self.winfo_width() if self.winfo_width() > 1 else int(self.cget("width"))
        h = self.winfo_height() if self.winfo_height() > 1 else int(self.cget("height"))
        fill = self.hover_fill if self.hover else self.fill
        border = fill if self.hover and self.border == self.fill else self.border
        round_rect(self, 1, 1, w - 1, h - 1, (h - 2) / 2, fill=fill, outline=border)
        self.create_text(w / 2, h / 2, text=self.text, fill=self.fg, font=font(self.size, "bold"))

    def click(self, event):
        if 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self.command()


class Segmented(tk.Frame):
    """A row of pill buttons where exactly one is selected."""

    def __init__(self, parent, options, value, on_change, text=str):
        super().__init__(parent, bg=parent.cget("bg"))
        self.value, self.on_change, self.buttons = value, on_change, {}
        for opt in options:
            b = Button(self, text(opt), lambda o=opt: self.select(o), height=38, size=13,
                       style="primary" if opt == value else "secondary")  # fmt: skip
            b.pack(side="left", padx=(0, 8))
            self.buttons[opt] = b

    def select(self, value):
        self.value = value
        for opt, b in self.buttons.items():
            b.set_style("primary" if opt == value else "secondary")
        self.on_change()


class ProgressBar(tk.Canvas):
    def __init__(self, parent, fraction, color, height=10):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0)
        self.fraction, self.color = min(max(fraction, 0), 1), color
        self.bind("<Configure>", self.draw)

    def draw(self, _event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        round_rect(self, 0, 0, w, h, h / 2, fill=NEUTRAL_SOFT, outline=NEUTRAL_SOFT)
        if self.fraction > 0:
            fw = max(h, w * self.fraction)
            round_rect(self, 0, 0, fw, h, h / 2, fill=self.color, outline=self.color)


class BalanceChart(tk.Canvas):
    """Savings balance over time, as a stepped area chart."""

    def __init__(self, parent, points, height=210):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0)
        self.points = points
        self.bind("<Configure>", self.draw)

    def draw(self, _event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if len(self.points) < 2:
            self.create_text(w / 2, h / 2, text="Your chart fills in as you use your account.",
                             fill=SUBTLE, font=font(13))  # fmt: skip
            return
        left, right, top, bottom = 52, w - 10, 12, h - 30
        days = [d.toordinal() for d, _ in self.points]
        values = [v for _, v in self.points]
        lo, hi = min(values), max(values)
        margin = (hi - lo) * 0.2 or max(hi * 0.05, 100)
        lo, hi = max(0, lo - margin), hi + margin
        d0, d1 = days[0], max(days[-1], days[0] + 1)

        def x_of(d):
            return left + (d - d0) / (d1 - d0) * (right - left)

        def y_of(v):
            return bottom - (v - lo) / (hi - lo) * (bottom - top)

        for i in range(4):
            v = lo + (hi - lo) * i / 3
            y = y_of(v)
            self.create_line(left, y, right, y, fill=LINE)
            self.create_text(left - 10, y, text=short(int(v)), anchor="e", fill=SUBTLE,
                             font=font(11))  # fmt: skip
        path, last_y = [], None
        for d, v in zip(days, values, strict=True):
            x, y = x_of(d), y_of(v)
            if last_y is not None:
                path += [x, last_y]  # balances hold steady between transactions
            path += [x, y]
            last_y = y
        self.create_polygon(
            [path[0], bottom, *path, path[-2], bottom], fill=INDIGO_SOFT, outline=""
        )
        self.create_line(path, fill=INDIGO, width=2.5, joinstyle="round", capstyle="round")
        x, y = path[-2], path[-1]
        self.create_oval(x - 5, y - 5, x + 5, y + 5, fill=SURFACE, outline=INDIGO, width=2.5)
        first, last = self.points[0][0], self.points[-1][0]
        self.create_text(left, h - 10, text=fmt_date(first), anchor="w", fill=SUBTLE,
                         font=font(11))  # fmt: skip
        self.create_text(right, h - 10, text=fmt_date(last), anchor="e", fill=SUBTLE,
                         font=font(11))  # fmt: skip


class ScrollArea(tk.Frame):
    """A vertically scrolling area; the app routes the mouse wheel and trackpad to it."""

    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, yscrollincrement=1)
        self.inner = tk.Frame(self.canvas, bg=BG)
        window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.pack(fill="both", expand=True)
        self.inner.bind("<Configure>", self.update_region)
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width))

    def update_region(self, _event=None):
        self.canvas.configure(scrollregion=(0, 0, self.inner.winfo_width(),
                                            self.inner.winfo_height()))  # fmt: skip

    def scroll(self, pixels):
        if self.inner.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(pixels), "units")


# ------------------------------------------------------------------- the app


class App(tk.Tk):
    def __init__(self, bank: Bank, simulated: bool = False):
        super().__init__()
        global FAMILY, MONO
        FAMILY = tkfont.nametofont("TkDefaultFont").actual()["family"]
        families = set(tkfont.families())
        MONO = next((f for f in ("Menlo", "Consolas", "DejaVu Sans Mono") if f in families), MONO)

        self.bank, self.simulated = bank, simulated
        self.user_id = None
        self.screen = None
        self.screen_class = None
        self.scroll_area = None
        self.since_last_visit = []

        self.title("OBGUI - Online Bank")
        self.geometry("1200x780")
        self.minsize(1080, 700)
        self.configure(bg=BG)
        setup_style(self)
        self.bind_all("<MouseWheel>", self.on_wheel)
        try:
            self.bind_all("<TouchpadScroll>", self.on_touchpad)  # trackpads, from Tk 9
        except tk.TclError:
            pass
        self.show(HomePage)

    def show(self, screen_class, toast=""):
        """Replace the current screen, rebuilt from fresh data.

        The new screen is laid out and drawn underneath the old one, then the old one
        is removed, so the window never shows a half-built screen.
        """
        old = self.screen
        self.scroll_area = None
        if self.user_id:
            self.bank.catch_up(self.user_id)  # in case the app was left open past midnight
        self.screen_class = screen_class
        if issubclass(screen_class, AuthScreen):
            new = screen_class(self)
        else:
            new = Shell(self, screen_class)
        new.place(x=0, y=0, relwidth=1, relheight=1)
        if old:
            tk.Misc.lower(new, old)
        self.update_idletasks()  # work out every widget's size
        for widget in descendants(new):
            if isinstance(widget, Card):
                widget.fit()  # cards size themselves to their contents
        self.update_idletasks()
        if old:
            old.destroy()
        self.screen = new
        if toast:
            self.toast(toast)

    def act(self, action, success: str):
        """Run a bank action; show the error if a rule is broken, else reload the screen."""
        try:
            action()
        except BankError as e:
            messagebox.showerror("Can't do that", str(e), parent=self)
            return
        self.show(self.screen_class, toast=success)

    def toast(self, message: str):
        w, h = measure(message, 14, "bold") + 76, 50
        c = tk.Canvas(self, width=w, height=h, bg=BG, highlightthickness=0)
        round_rect(c, 0, 0, w, h, h / 2, fill=NAVY, outline=NAVY)
        c.create_oval(16, h / 2 - 11, 38, h / 2 + 11, fill=GOOD, outline=GOOD)
        c.create_text(27, h / 2, text="✓", fill="white", font=font(12, "bold"))
        c.create_text(52, h / 2, text=message, anchor="w", fill="white", font=font(14, "bold"))
        c.place(relx=0.5, rely=1.0, y=-28, anchor="s")
        tk.Misc.lift(c)  # Canvas.lift() raises drawn items, not the widget
        c.after(3500, c.destroy)

    def on_wheel(self, event):
        if self.scroll_area:
            steps = event.delta // 120 if abs(event.delta) >= 120 else event.delta
            self.scroll_area.scroll(-steps * 40)

    def on_touchpad(self, event):
        if self.scroll_area:
            dy = event.delta & 0xFFFF  # Tk packs the x and y movement into one number
            if dy >= 0x8000:
                dy -= 0x10000
            self.scroll_area.scroll(-dy)


# ------------------------------------------------------------------- logged out


class BrandArt(tk.Canvas):
    """The left half of the logged-out screens."""

    def __init__(self, parent):
        super().__init__(parent, bg=NAVY, highlightthickness=0)
        self.bind("<Configure>", self.draw)

    def draw(self, _event=None):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        gradient(self, 0, 0, w, h, BRAND_GRADIENT, vertical=True)
        for x1, y1, x2, y2 in [
            (w * 0.45, -h * 0.25, w * 1.35, h * 0.45),
            (w * 0.62, -h * 0.08, w * 1.18, h * 0.30),
            (-w * 0.45, h * 0.62, w * 0.55, h * 1.35),
        ]:
            self.create_oval(x1, y1, x2, y2, outline="#26357a", width=2)
        draw_logo(self, 52, 48, 44, stop(BRAND_GRADIENT, 60 / h))
        self.create_text(110, 62, text="OBGUI", anchor="w", fill="white", font=font(20, "bold"))
        self.create_text(110, 84, text="Online Bank", anchor="w", fill=NAVY_TEXT, font=font(12))

        top = max(150, h * 0.2)
        headline = self.create_text(52, top, text="Banking that\nkeeps time.", anchor="nw",
                                    fill="white", font=font(40, "bold"))  # fmt: skip
        below = self.bbox(headline)[3] + 14  # stack by measured height: fonts differ by system
        subtitle = self.create_text(52, below, anchor="nw", fill=NAVY_TEXT, font=font(15),
                                    text="Savings interest, card bills and loans that move\n"
                                         "with the calendar, even while you're away.")  # fmt: skip
        cy = self.bbox(subtitle)[3] + 30
        upper, lower = stop(BRAND_GRADIENT, cy / h), stop(BRAND_GRADIENT, (cy + 214) / h)
        draw_card(self, 52, cy, "Your name", "2026", "12/30", [upper, upper, lower, lower])
        self.create_text(52, h - 36, text="By Girish K", anchor="w", fill=NAVY_TEXT, font=font(12))


class AuthScreen(tk.Frame):
    title = ""
    subtitle = ""

    def __init__(self, app: App):
        super().__init__(app, bg=BG)
        self.app, self.bank = app, app.bank
        self.columnconfigure(0, weight=5, uniform="halves")
        self.columnconfigure(1, weight=6, uniform="halves")
        self.rowconfigure(0, weight=1)
        BrandArt(self).grid(row=0, column=0, sticky="nsew")
        right = tk.Frame(self, bg=BG)
        right.grid(row=0, column=1, sticky="nsew")
        self.box = tk.Frame(right, bg=BG)
        self.box.place(relx=0.5, rely=0.5, anchor="center", width=400)
        label(self.box, self.title, 30, "bold").pack(fill="x")
        label(self.box, self.subtitle, 14, fg=MUTED, wrap=400).pack(fill="x", pady=(6, 22))
        self.build(self.box)

    def build(self, box):
        raise NotImplementedError

    def field(self, box, text, show="", hint=""):
        line = tk.Frame(box, bg=BG)
        line.pack(fill="x", pady=(0, 6))
        label(line, text, 12, "bold", fg=MUTED).pack(side="left")
        if hint:
            label(line, hint, 11, fg=SUBTLE).pack(side="right")
        entry = ttk.Entry(box, font=font(15), show=show)
        entry.pack(fill="x", pady=(0, 12))
        return entry


class HomePage(AuthScreen):
    title = "Welcome to OBGUI"
    subtitle = "Log in to your account, or open a new one. Every new account starts with 10,000.00."

    def build(self, box):
        Button(box, "Log in", lambda: self.app.show(LoginPage)).pack(fill="x", pady=(0, 12))
        Button(box, "Open an account", lambda: self.app.show(SignupPage), "secondary").pack(
            fill="x", pady=(0, 12)
        )
        Button(box, "Exit", self.app.destroy, "ghost").pack(fill="x")


class LoginPage(AuthScreen):
    title = "Log in"
    subtitle = "Interest is added for every day since your last visit."

    def build(self, box):
        self.username = self.field(box, "Username")
        self.password = self.field(box, "Password", show="•")
        for entry in (self.username, self.password):
            entry.bind("<Return>", lambda _: self.submit())
        Button(box, "Log in", self.submit).pack(fill="x", pady=(8, 12))
        Button(box, "Back", lambda: self.app.show(HomePage), "ghost").pack(fill="x")
        self.username.focus()

    def submit(self):
        try:
            user_id, changes = self.bank.log_in(self.username.get(), self.password.get())
        except BankError as e:
            self.password.delete(0, "end")
            messagebox.showerror("Can't log in", str(e), parent=self.app)
            return
        self.app.user_id = user_id
        self.app.since_last_visit = changes
        self.app.show(OverviewPage)


class SignupPage(AuthScreen):
    title = "Open an account"
    subtitle = "It takes a minute. 10,000.00 goes into your savings straight away."

    def build(self, box):
        self.entries = {
            "username": self.field(box, "Username", hint="3 to 20 letters, numbers or _"),
            "password": self.field(box, "Password", show="•", hint="At least 8 characters"),
            "confirm": self.field(box, "Confirm password", show="•"),
            "dob": self.field(box, "Date of birth", hint="YYYY-MM-DD"),
            "email": self.field(box, "Email"),
        }
        Button(box, "Open account", self.submit).pack(fill="x", pady=(6, 10))
        Button(box, "Back", lambda: self.app.show(HomePage), "ghost").pack(fill="x")
        self.entries["username"].focus()

    def submit(self):
        f = {name: entry.get() for name, entry in self.entries.items()}
        if f["password"] != f["confirm"]:
            messagebox.showerror("Can't open account", "The passwords don't match.",
                                 parent=self.app)  # fmt: skip
            return
        try:
            user_id, customer_id = self.bank.open_account(
                f["username"], f["password"], f["dob"], f["email"]
            )
        except BankError as e:
            messagebox.showerror("Can't open account", str(e), parent=self.app)
            return
        self.app.user_id = user_id
        self.app.show(OverviewPage, toast="Account opened. 10,000.00 is in your savings.")
        messagebox.showinfo("Account opened",
                            f"Your customer ID is {customer_id}.\nPlease note it down.",
                            parent=self.app)  # fmt: skip


# ------------------------------------------------------------------- logged in


class Shell(tk.Frame):
    """Sidebar, top bar and a scrolling content area, around one logged-in page."""

    def __init__(self, app: App, page_class):
        super().__init__(app, bg=BG)
        self.app = app
        user = app.bank.profile(app.user_id)

        side = tk.Frame(self, bg=NAVY, width=240)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        logo = tk.Canvas(side, height=96, bg=NAVY, highlightthickness=0)
        logo.pack(fill="x")
        draw_logo(logo, 24, 30, 40, NAVY)
        logo.create_text(76, 42, text="OBGUI", anchor="w", fill="white", font=font(18, "bold"))
        logo.create_text(76, 62, text="Online Bank", anchor="w", fill=NAVY_TEXT, font=font(11))

        label(side, "MENU", 10, "bold", fg="#5d6a8f").pack(fill="x", padx=30, pady=(8, 6))
        for cls in NAV_PAGES:
            self.nav_item(side, cls, active=cls is page_class)

        bottom = tk.Frame(side, bg=NAVY)
        bottom.pack(side="bottom", fill="x", padx=20, pady=22)
        tk.Frame(side, bg=NAVY_2, height=1).pack(side="bottom", fill="x", padx=20)
        chip = tk.Frame(bottom, bg=NAVY)
        chip.pack(fill="x", pady=(0, 14))
        avatar = tk.Canvas(chip, width=40, height=40, bg=NAVY, highlightthickness=0)
        avatar.create_oval(1, 1, 39, 39, fill=INDIGO, outline=INDIGO)
        avatar.create_text(20, 20, text=user["username"][:2].upper(), fill="white",
                           font=font(13, "bold"))  # fmt: skip
        avatar.pack(side="left")
        names = tk.Frame(chip, bg=NAVY)
        names.pack(side="left", padx=12)
        label(names, user["username"], 14, "bold", fg="white").pack(fill="x")
        label(names, f"ID {user['customer_id']}", 11, fg=NAVY_TEXT).pack(fill="x")
        Button(bottom, "Log out", self.log_out, "dark", height=40, size=13).pack(fill="x")

        main = tk.Frame(self, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        top = tk.Frame(main, bg=BG)
        top.pack(fill="x", padx=40, pady=(28, 18))
        heading = tk.Frame(top, bg=BG)
        heading.pack(side="left")
        if app.simulated:
            badge = pill(top, f"Simulated date  ·  {fmt_date(app.bank.today())}", INDIGO,
                         INDIGO_SOFT)  # fmt: skip
        else:
            badge = pill(top, f"Today  ·  {fmt_date(app.bank.today())}", MUTED, SURFACE, LINE)
        badge.pack(side="right")

        scroll = ScrollArea(main)
        scroll.pack(fill="both", expand=True)
        app.scroll_area = scroll
        content = tk.Frame(scroll.inner, bg=BG)
        content.pack(fill="x", padx=40, pady=(0, 40))
        page = page_class(app, content, user)

        title, subtitle = page.heading()
        label(heading, title, 26, "bold").pack(fill="x")
        label(heading, subtitle, 14, fg=MUTED).pack(fill="x", pady=(2, 0))

    def nav_item(self, side, page_class, active):
        bg = NAVY_2 if active else NAVY
        row = tk.Frame(side, bg=bg)
        row.pack(fill="x", padx=16, pady=2)
        tk.Frame(row, bg=INDIGO if active else bg, width=4).pack(side="left", fill="y")
        text = label(row, page_class.nav_label, 14, "bold" if active else "normal",
                     fg="white" if active else NAVY_TEXT, padx=16, pady=11)  # fmt: skip
        text.pack(fill="x")
        clickable(row, lambda: self.app.show(page_class))
        if not active:

            def paint(color):
                for w in (row, text, *row.winfo_children()):
                    w.configure(bg=color)

            row.bind("<Enter>", lambda _: paint(NAVY_HOVER))
            row.bind("<Leave>", lambda _: paint(NAVY))

    def log_out(self):
        self.app.user_id = None
        self.app.show(HomePage, toast="Logged out.")


class Page:
    nav_label = ""

    def __init__(self, app: App, parent, user):
        self.app, self.bank, self.uid, self.user = app, app.bank, app.user_id, user
        self.summary = self.bank.summary(self.uid)
        self.build(parent)

    def heading(self) -> tuple[str, str]:
        raise NotImplementedError

    def build(self, parent):
        raise NotImplementedError

    # layout helpers

    def card(self, parent):
        c = Card(parent)
        c.pack(fill="x", pady=(0, 22))
        return c.body

    def columns(self, parent, weights=(1, 1)):
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=(0, 22))
        bodies = []
        for i, weight in enumerate(weights):
            row.columnconfigure(i, weight=weight, uniform="columns")
            c = Card(row)
            gap_left = 0 if i == 0 else 11
            gap_right = 0 if i == len(weights) - 1 else 11
            c.grid(row=0, column=i, sticky="nsew", padx=(gap_left, gap_right))
            bodies.append(c.body)
        return bodies

    def section(self, body, title):
        label(body, title, 16, "bold").pack(fill="x", pady=(0, 14))

    def big_amount(self, body, caption, cents, size=34):
        label(body, caption, 13, fg=MUTED).pack(fill="x")
        label(body, fmt(cents), size, "bold").pack(fill="x", pady=(2, 10))

    def amount_field(self, body, text="Amount"):
        label(body, text, 12, "bold", fg=MUTED).pack(fill="x", pady=(0, 6))
        entry = ttk.Entry(body, font=font(15))
        entry.pack(fill="x", pady=(0, 16))
        return entry

    def button_row(self, body, specs):
        row = tk.Frame(body, bg=SURFACE)
        row.pack(fill="x")
        for i, (text, command, style) in enumerate(specs):
            Button(row, text, command, style).pack(side="left", padx=(0 if i == 0 else 10, 0))

    def amount_action(self, entry, method, success):
        """Read the amount box, call a Bank method with it, report success."""
        try:
            amount = parse_amount(entry.get())
        except BankError as e:
            messagebox.showerror("Can't do that", str(e), parent=self.app)
            return
        self.app.act(lambda: method(self.uid, amount), success.format(fmt(amount)))

    def transactions(self, body, rows, show_account=False):
        if not rows:
            label(body, "Nothing here yet.", 13, fg=SUBTLE).pack(fill="x", pady=8)
        for i, r in enumerate(rows):
            if i:
                tk.Frame(body, bg=LINE, height=1).pack(fill="x")
            transaction_row(body, r, show_account).pack(fill="x", pady=10)

    def savings_points(self):
        rows = list(reversed(self.bank.history(self.uid, "savings")))
        points = [(date.fromisoformat(r["on_date"]), r["balance_after"]) for r in rows]
        points.append((self.summary.today, self.summary.savings))
        return points


def transaction_row(parent, r, show_account):
    kind, amount = r["kind"], r["amount"]
    good = amount > 0 if kind == "savings" else amount < 0  # good for the customer
    sign = "+" if amount > 0 else "−"
    if r["description"].startswith("Interest"):
        glyph, fg, bg = "%", INDIGO, INDIGO_SOFT
    elif good:
        glyph, fg, bg = sign, GOOD, GOOD_SOFT
    else:
        glyph, fg, bg = sign, MUTED, NEUTRAL_SOFT

    row = tk.Frame(parent, bg=SURFACE)
    icon = tk.Canvas(row, width=40, height=40, bg=SURFACE, highlightthickness=0)
    icon.create_oval(0, 0, 40, 40, fill=bg, outline=bg)
    icon.create_text(20, 20, text=glyph, fill=fg, font=font(16, "bold"))
    icon.pack(side="left")
    right = tk.Frame(row, bg=SURFACE)
    right.pack(side="right")
    tk.Label(right, text=f"{sign}{fmt(abs(amount))}", font=font(14, "bold"), bg=SURFACE,
             fg=GOOD if good else INK, anchor="e").pack(fill="x")  # fmt: skip
    caption = "Balance" if kind == "savings" else "Owed"
    tk.Label(right, text=f"{caption} {fmt(r['balance_after'])}", font=font(12), bg=SURFACE,
             fg=MUTED, anchor="e").pack(fill="x")  # fmt: skip
    middle = tk.Frame(row, bg=SURFACE)
    middle.pack(side="left", padx=14, fill="x", expand=True)
    label(middle, r["description"], 14, "bold").pack(fill="x")
    when = fmt_date(date.fromisoformat(r["on_date"]))
    sub = f"{when}  ·  {ACCOUNT_NAMES[kind]}" if show_account else when
    label(middle, sub, 12, fg=MUTED).pack(fill="x")
    return row


def card_status(s):
    if s.card_owed == 0:
        return "Nothing owed", MUTED, NEUTRAL_SOFT
    if s.card_overdue:
        return f"Overdue since {fmt_date(s.card_due)}", BAD, BAD_SOFT
    return f"Interest-free until {fmt_date(s.card_due)}", GOOD, GOOD_SOFT


def loan_status(s):
    if s.loan_owed == 0:
        return "No active loan", MUTED, NEUTRAL_SOFT
    if s.loan_overdue:
        return f"Overdue since {fmt_date(s.loan_due)}", BAD, BAD_SOFT
    return f"Due {fmt_date(s.loan_due)}", INDIGO, INDIGO_SOFT


class BalanceHero(tk.Canvas):
    """The gradient card at the top of the overview."""

    def __init__(self, parent, app, summary):
        super().__init__(parent, height=210, bg=BG, highlightthickness=0)
        self.app, self.s = app, summary
        self.bind("<Configure>", self.draw)

    def draw(self, _event=None):
        self.delete("all")
        w, h, s = self.winfo_width(), self.winfo_height(), self.s
        gradient(self, 0, 0, w, h, HERO_GRADIENT)
        for x1, y1, x2, y2 in [(w - 260, -120, w + 120, 260), (w - 170, -40, w + 60, 190)]:
            self.create_oval(x1, y1, x2, y2, outline="#7b50e6", width=2)
        round_corners(self, 0, 0, w, h, 22, [BG] * 4)
        self.create_text(34, 38, text="Savings balance", anchor="w", fill="#c7d2fe", font=font(14))
        self.create_text(32, 84, text=fmt(s.savings), anchor="w", fill="white",
                         font=font(44, "bold"))  # fmt: skip
        net = s.savings - s.card_owed - s.loan_owed
        stats = [("Card owed", fmt(s.card_owed)), ("Loan owed", fmt(s.loan_owed)),
                 ("Net position", fmt(net))]  # fmt: skip
        for i, (caption, value) in enumerate(stats):
            x = 34 + i * 190
            self.create_text(x, 146, text=caption, anchor="w", fill="#c7d2fe", font=font(12))
            self.create_text(x, 170, text=value, anchor="w", fill="white", font=font(17, "bold"))
        x = w - 30
        x -= canvas_button(self, x, 30, "Use card", lambda: self.app.show(CardPage),
                           "#ffffff", INDIGO_DARK, "#e0e7ff", "card") + 10  # fmt: skip
        canvas_button(self, x, 30, "Move money", lambda: self.app.show(SavingsPage),
                      "#5b3fd6", "white", "#6b4fe6", "move")  # fmt: skip


class OverviewPage(Page):
    nav_label = "Overview"

    def heading(self):
        hour = datetime.now().hour
        part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
        return f"Good {part}, {self.user['username']}", "Here's where your money stands."

    def build(self, parent):
        s = self.summary
        if self.app.since_last_visit:
            self.visit_banner(parent, self.app.since_last_visit)
            self.app.since_last_visit = []

        BalanceHero(parent, self.app, s).pack(fill="x", pady=(0, 22))

        chart_body, accounts_body = self.columns(parent, (3, 2))
        self.section(chart_body, "Savings over time")
        BalanceChart(chart_body, self.savings_points()).pack(fill="x")

        self.section(accounts_body, "Your accounts")
        rows = [
            ("savings", "3% a year", s.savings, SavingsPage),
            ("card", card_status(s)[0], s.card_owed, CardPage),
            ("loan", loan_status(s)[0], s.loan_owed, LoanPage),
        ]
        for i, (kind, status, amount, page) in enumerate(rows):
            if i:
                tk.Frame(accounts_body, bg=LINE, height=1).pack(fill="x")
            row = tk.Frame(accounts_body, bg=SURFACE)
            row.pack(fill="x", pady=12)
            dot = tk.Canvas(row, width=12, height=12, bg=SURFACE, highlightthickness=0)
            dot.create_oval(1, 1, 11, 11, fill=ACCOUNT_COLORS[kind], outline=ACCOUNT_COLORS[kind])
            dot.pack(side="left", padx=(0, 12))
            label(row, fmt(amount), 15, "bold").pack(side="right")
            names = tk.Frame(row, bg=SURFACE)
            names.pack(side="left", fill="x", expand=True)
            label(names, ACCOUNT_NAMES[kind], 14, "bold").pack(fill="x")
            label(names, status, 12, fg=MUTED, wrap=400).pack(fill="x")
            clickable(row, lambda p=page: self.app.show(p))

        activity = self.card(parent)
        self.section(activity, "Recent activity")
        self.transactions(activity, self.bank.history(self.uid, limit=6), show_account=True)

    def visit_banner(self, parent, changes):
        body = self.card(parent)
        days = max(c.days for c in changes)
        title = f"Since your last visit: {days} day{'s' if days != 1 else ''}"
        label(body, title, 15, "bold").pack(fill="x")
        parts = []
        for c in changes:
            verb = "earned" if c.kind == "savings" else "charged"
            parts.append(f"{ACCOUNT_NAMES[c.kind]}: {fmt(c.amount)} interest {verb}")
        label(body, "      ".join(parts), 13, fg=MUTED, wrap=820).pack(fill="x", pady=(4, 0))


class SavingsPage(Page):
    nav_label = "Savings"

    def heading(self):
        return "Savings", "3% a year, added for every day that passes."

    def build(self, parent):
        s = self.summary
        rows = self.bank.history(self.uid, "savings")
        left, right = self.columns(parent)
        self.big_amount(left, "Balance", s.savings, 38)
        pill(left, "3.00% a year", INDIGO, INDIGO_SOFT).pack(anchor="w")
        earned = sum(r["amount"] for r in rows if r["description"].startswith("Interest"))
        label(left, f"Interest earned so far: {fmt(earned)}", 13, fg=MUTED).pack(
            fill="x", pady=(14, 0)
        )

        self.section(right, "Move money")
        entry = self.amount_field(right)
        self.button_row(right, [
            ("Deposit", lambda: self.amount_action(entry, self.bank.deposit, "Deposited {}."),
             "primary"),
            ("Withdraw", lambda: self.amount_action(entry, self.bank.withdraw, "Withdrew {}."),
             "secondary"),
        ])  # fmt: skip
        entry.focus()

        chart = self.card(parent)
        self.section(chart, "Balance over time")
        BalanceChart(chart, self.savings_points()).pack(fill="x")

        register = self.card(parent)
        self.section(register, "Account register")
        self.transactions(register, rows[:200])


class CardPage(Page):
    nav_label = "Credit card"

    def heading(self):
        return "Credit card", f"{fmt(CARD_LIMIT)} limit, {CARD_GRACE_DAYS} days interest-free."

    def build(self, parent):
        s = self.summary
        digits = "".join(ch for ch in self.user["customer_id"] if ch.isdigit())
        last4 = (digits * 4)[:4]
        opened = date.fromisoformat(self.user["opened_on"])
        expiry = f"{opened.month:02d}/{(opened.year + 4) % 100:02d}"

        left, right = self.columns(parent)
        art = tk.Canvas(left, width=344, height=218, bg=SURFACE, highlightthickness=0)
        art.pack(anchor="w", pady=(0, 18))
        draw_card(art, 2, 2, self.user["username"], last4, expiry, [SURFACE] * 4)
        self.big_amount(left, "Owed", s.card_owed, 30)
        text, fg, bg = card_status(s)
        pill(left, text, fg, bg).pack(anchor="w", pady=(0, 16))
        ProgressBar(left, s.card_owed / CARD_LIMIT, VIOLET).pack(fill="x")
        label(left, f"Available {fmt(s.card_available)} of {fmt(CARD_LIMIT)}", 12,
              fg=MUTED).pack(fill="x", pady=(8, 0))  # fmt: skip

        self.section(right, "Use your card")
        label(right, f"Withdraw cash into savings. It's interest-free for {CARD_GRACE_DAYS} days "
                     "from your first withdrawal; after that, 3% a month until it's paid in full.",
              13, fg=MUTED, wrap=380).pack(fill="x", pady=(0, 18))  # fmt: skip
        entry = self.amount_field(right)
        specs = [("Withdraw", lambda: self.amount_action(
            entry, self.bank.card_withdraw, "Withdrew {} into savings."), "primary")]  # fmt: skip
        if s.card_owed:
            specs += [
                ("Repay", lambda: self.amount_action(entry, self.bank.card_repay,
                                                     "Repaid {} from savings."), "secondary"),
                ("Pay in full", self.pay_in_full, "ghost"),
            ]  # fmt: skip
        self.button_row(right, specs)

        register = self.card(parent)
        self.section(register, "Account register")
        self.transactions(register, self.bank.history(self.uid, "card", 200))

    def pay_in_full(self):
        owed = self.summary.card_owed
        self.app.act(lambda: self.bank.card_repay(self.uid, owed),
                     f"Paid {fmt(owed)}. Nothing owed.")  # fmt: skip


class LoanPage(Page):
    nav_label = "Loan"

    def heading(self):
        return "Loan", "12% a year, charged only for the days you keep the money."

    def build(self, parent):
        s = self.summary
        rows = self.bank.history(self.uid, "loan")
        left, right = self.columns(parent)
        self.big_amount(left, "Owed", s.loan_owed, 38)
        text, fg, bg = loan_status(s)
        pill(left, text, fg, bg).pack(anchor="w", pady=(0, 18))
        if s.loan_owed:
            paid = 0
            for r in rows:  # newest first, back to when this loan was taken
                if r["description"].startswith("Loan taken"):
                    break
                if r["amount"] < 0:
                    paid -= r["amount"]
            ProgressBar(left, paid / (paid + s.loan_owed), TEAL).pack(fill="x")
            label(left, f"Repaid {fmt(paid)} so far", 12, fg=MUTED).pack(fill="x", pady=(8, 0))
            self.repay_form(right)
        else:
            label(left, f"Borrow {fmt(LOAN_MIN)} to {fmt(LOAN_MAX)} over 1 to 5 years. Repay "
                        "early and you pay less interest.", 13, fg=MUTED,
                  wrap=380).pack(fill="x")  # fmt: skip
            self.borrow_form(right)

        register = self.card(parent)
        self.section(register, "Account register")
        self.transactions(register, rows[:200])

    def repay_form(self, body):
        self.section(body, "Repay from savings")
        label(body, "You can take another loan once this one is paid off.", 13, fg=MUTED,
              wrap=380).pack(fill="x", pady=(0, 18))  # fmt: skip
        entry = self.amount_field(body)
        self.button_row(body, [
            ("Repay", lambda: self.amount_action(entry, self.bank.loan_repay,
                                                 "Repaid {} from savings."), "primary"),
            ("Pay in full", self.pay_in_full, "secondary"),
        ])  # fmt: skip

    def borrow_form(self, body):
        self.section(body, "Take a loan")
        self.amount = self.amount_field(body)
        label(body, "Term", 12, "bold", fg=MUTED).pack(fill="x", pady=(0, 6))
        self.years = Segmented(body, list(LOAN_YEARS), 1, self.update_preview,
                               text=lambda y: f"{y} yr")  # fmt: skip
        self.years.pack(anchor="w", pady=(0, 16))
        self.preview = label(body, "", 13, fg=MUTED)
        self.preview.pack(fill="x", pady=(0, 16))
        self.amount.bind("<KeyRelease>", lambda _: self.update_preview())
        self.button_row(body, [("Take loan", self.take_loan, "primary")])

    def update_preview(self):
        try:
            amount = parse_amount(self.amount.get())
        except BankError:
            self.preview.config(text="")
            return
        cost = loan_cost(amount, self.years.value)
        self.preview.config(text=f"If repaid on the due date: {fmt(cost)}")

    def take_loan(self):
        try:
            amount = parse_amount(self.amount.get())
        except BankError as e:
            messagebox.showerror("Can't do that", str(e), parent=self.app)
            return
        years = self.years.value
        if not messagebox.askyesno(
            "Take this loan?",
            f"Borrow {fmt(amount)} for {years} year{'s' if years > 1 else ''}?\n\n"
            f"If you repay nothing early, you'll owe {fmt(loan_cost(amount, years))} "
            "on the due date.",
            parent=self.app,
        ):
            return
        self.app.act(lambda: self.bank.take_loan(self.uid, amount, years),
                     f"Borrowed {fmt(amount)}. It's in your savings.")  # fmt: skip

    def pay_in_full(self):
        owed = self.summary.loan_owed
        self.app.act(lambda: self.bank.loan_repay(self.uid, owed),
                     f"Paid {fmt(owed)}. Your loan is closed.")  # fmt: skip


class ProfilePage(Page):
    nav_label = "Profile"

    def heading(self):
        return "Profile", "Your account details."

    def build(self, parent):
        user = self.user
        body = self.card(parent)
        top = tk.Frame(body, bg=SURFACE)
        top.pack(fill="x", pady=(0, 18))
        avatar = tk.Canvas(top, width=64, height=64, bg=SURFACE, highlightthickness=0)
        gradient(avatar, 0, 0, 64, 64, [INDIGO, VIOLET])
        round_corners(avatar, 0, 0, 64, 64, 32, [SURFACE] * 4)
        avatar.create_text(32, 32, text=user["username"][:2].upper(), fill="white",
                           font=font(20, "bold"))  # fmt: skip
        avatar.pack(side="left")
        names = tk.Frame(top, bg=SURFACE)
        names.pack(side="left", padx=18)
        label(names, user["username"], 20, "bold").pack(fill="x")
        label(names, f"Customer ID {user['customer_id']}", 13, fg=MUTED).pack(fill="x")

        dob = date.fromisoformat(user["date_of_birth"])
        today = self.summary.today
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        details = [
            ("Customer ID", user["customer_id"]),
            ("Username", user["username"]),
            ("Date of birth", f"{fmt_date(dob)}  (age {age})"),
            ("Email", user["email"]),
            ("Customer since", fmt_date(date.fromisoformat(user["opened_on"]))),
        ]
        for name, value in details:
            tk.Frame(body, bg=LINE, height=1).pack(fill="x")
            row = tk.Frame(body, bg=SURFACE)
            row.pack(fill="x", pady=12)
            label(row, name, 13, fg=MUTED, width=18).pack(side="left")
            label(row, value, 14, "bold").pack(side="left")


NAV_PAGES = [OverviewPage, SavingsPage, CardPage, LoanPage, ProfilePage]
