#!/usr/bin/env python3
"""番茄钟 — Pomodoro Timer Desktop App"""

import json
import os
import subprocess
import tkinter as tk
from datetime import date

# ── Configuration ──────────────────────────────────────────────────────────
WORK_MIN = 25
SHORT_MIN = 5
LONG_MIN = 15
CYCLE_POMODOROS = 4
DATA_FILE = os.path.expanduser("~/.pomodoro.json")

BG = "#f8f9fa"
FG = "#212529"
MUTED = "#adb5bd"
GRAY = "#dee2e6"
WORK_C = "#e74c3c"
BREAK_C = "#2ecc71"
LONG_C = "#3498db"
BTN_BG = "#e9ecef"
BTN_ACTIVE = "#ced4da"

S_WORK = "work"
S_SHORT = "short"
S_LONG = "long"

STATE_INFO = {
    S_WORK:  ("专注中", WORK_C, WORK_MIN * 60),
    S_SHORT: ("短休息", BREAK_C, SHORT_MIN * 60),
    S_LONG:  ("长休息", LONG_C, LONG_MIN * 60),
}


# ── Helpers ─────────────────────────────────────────────────────────────────
def load_count() -> int:
    try:
        with open(DATA_FILE) as f:
            d = json.load(f)
        return d.get(str(date.today()), 0)
    except (FileNotFoundError, json.JSONDecodeError):
        return 0


def save_count(n: int) -> None:
    d = {}
    try:
        with open(DATA_FILE) as f:
            d = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    d[str(date.today())] = n
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, DATA_FILE)


def notify(title: str, msg: str) -> None:
    """macOS 通知中心 + 系统声音."""
    subprocess.run(
        ["osascript", "-e", f'display notification "{msg}" with title "{title}"'],
        capture_output=True,
    )
    subprocess.Popen(
        ["afplay", "/System/Library/Sounds/Ping.aiff"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def fmt_time(seconds: int) -> str:
    m, s = divmod(seconds, 60)
    return f"{m:02d}:{s:02d}"


# ── Application ─────────────────────────────────────────────────────────────
class PomodoroApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("番茄钟")
        self.root.geometry("380x520")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        # Timer state
        self.state = S_WORK
        self.remaining = WORK_MIN * 60
        self.running = False
        self.timer_id: int | None = None

        # Stats
        self.today_count = load_count()
        self.cycle_count = 0  # pomodoros completed in current long-break cycle

        self.ontop = tk.BooleanVar(value=False)

        self._build_ui()
        self._refresh()
        self._bind_keys()

    # ── UI construction ──────────────────────────────────────────────────

    def _build_ui(self) -> None:
        # Title
        tk.Label(
            self.root, text="🍅 番茄钟",
            font=("Helvetica", 20, "bold"), bg=BG, fg=FG,
        ).pack(pady=(30, 0))

        # Timer canvas
        self.cv = tk.Canvas(
            self.root, width=220, height=220, bg=BG, highlightthickness=0,
        )
        self.cv.pack(pady=(16, 0))
        self._draw_canvas()

        # Status label
        self.status_lbl = tk.Label(
            self.root, text="专注中",
            font=("Helvetica", 13), bg=BG, fg=WORK_C,
        )
        self.status_lbl.pack(pady=(6, 0))

        # Buttons
        btn_frame = tk.Frame(self.root, bg=BG)
        btn_frame.pack(pady=(16, 0))

        self.btn_start = tk.Button(
            btn_frame, text="开始", command=self.toggle,
            font=("Helvetica", 12), bg=BTN_BG, fg=FG,
            activebackground=BTN_ACTIVE, relief=tk.FLAT,
            padx=24, pady=8, cursor="hand2", borderwidth=0,
        )
        self.btn_start.pack(side=tk.LEFT, padx=6)

        self.btn_reset = tk.Button(
            btn_frame, text="重置", command=self.reset,
            font=("Helvetica", 12), bg=BTN_BG, fg=FG,
            activebackground=BTN_ACTIVE, relief=tk.FLAT,
            padx=24, pady=8, cursor="hand2", borderwidth=0,
        )
        self.btn_reset.pack(side=tk.LEFT, padx=6)

        # Today count
        self.count_frame = tk.Frame(self.root, bg=BG)
        self.count_frame.pack(pady=(20, 0))
        self._render_count()

        # Options
        opts_frame = tk.Frame(self.root, bg=BG)
        opts_frame.pack(pady=(10, 0))
        tk.Checkbutton(
            opts_frame, text="窗口置顶", variable=self.ontop,
            font=("Helvetica", 11), bg=BG, fg=MUTED,
            selectcolor=BG, activebackground=BG,
            command=self._toggle_ontop,
        ).pack()

    def _draw_canvas(self) -> None:
        self.cv.delete("all")
        x0, y0, x1, y1 = 20, 20, 200, 200
        cx = cy = (x0 + x1) / 2

        # 359 not 360 to hide anti-aliasing seam where arc ends meet
        self.cv.create_arc(
            x0, y0, x1, y1, start=0, extent=359,
            style="arc", width=8, outline=GRAY,
        )

        self.arc = self.cv.create_arc(
            x0, y0, x1, y1, start=90, extent=0,
            style="arc", width=8, outline=WORK_C,
        )

        self.txt_time = self.cv.create_text(
            cx, cy - 6, text="25:00",
            font=("Helvetica", 44, "bold"), fill=FG,
        )

        self.txt_state = self.cv.create_text(
            cx, cy + 42, text="专注中",
            font=("Helvetica", 12), fill=MUTED,
        )

    # ── Timer logic ──────────────────────────────────────────────────────

    def _stop_timer(self) -> None:
        self.running = False
        if self.timer_id:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None

    def toggle(self) -> None:
        if self.running:
            self._stop_timer()
        else:
            self.running = True
            self.timer_id = self.root.after(1000, self._tick)
        self._refresh()

    def reset(self) -> None:
        self._stop_timer()
        self.remaining = STATE_INFO[self.state][2]
        self._refresh()

    def _tick(self) -> None:
        if not self.running:
            return
        self.remaining -= 1
        if self.remaining <= 0:
            self._complete()
            return
        self._refresh()
        self.timer_id = self.root.after(1000, self._tick)

    def _complete(self) -> None:
        self.running = False
        self.timer_id = None

        prev_state = self.state
        if self.state == S_WORK:
            self.today_count += 1
            save_count(self.today_count)
            self.cycle_count += 1
            self.state = S_LONG if self.cycle_count % CYCLE_POMODOROS == 0 else S_SHORT
        else:
            self.state = S_WORK

        self.remaining = STATE_INFO[self.state][2]
        self._refresh()
        self._render_count()

        name = STATE_INFO[self.state][0]
        title = "🍅 专注完成！" if prev_state == S_WORK else "☕ 休息结束！"
        notify(title, f"该{name}了。")

    # ── UI refresh ───────────────────────────────────────────────────────

    def _refresh(self) -> None:
        name, color, _ = STATE_INFO[self.state]
        progress = self.remaining / STATE_INFO[self.state][2]

        self.cv.itemconfig(self.txt_time, text=fmt_time(self.remaining))
        self.cv.itemconfig(self.arc, extent=-360 * progress, outline=color)
        self.cv.itemconfig(self.txt_state, text=name)
        self.status_lbl.config(text=name, fg=color)
        self.btn_start.config(text="暂停" if self.running else "开始")

    def _render_count(self) -> None:
        for w in self.count_frame.winfo_children():
            w.destroy()

        tk.Label(
            self.count_frame, text="今日完成",
            font=("Helvetica", 11), bg=BG, fg=MUTED,
        ).pack()

        row = tk.Frame(self.count_frame, bg=BG)
        row.pack(pady=(4, 0))
        for i in range(min(self.today_count, 10)):
            tk.Label(
                row, text="●", font=("Helvetica", 10),
                fg=WORK_C, bg=BG,
            ).pack(side=tk.LEFT, padx=1)

        tk.Label(
            self.count_frame, text=f"  {self.today_count} 个番茄",
            font=("Helvetica", 11), bg=BG, fg=FG,
        ).pack()

    def _toggle_ontop(self) -> None:
        self.root.attributes("-topmost", self.ontop.get())

    # ── Keyboard ─────────────────────────────────────────────────────────

    def _bind_keys(self) -> None:
        self.root.bind("<space>", lambda _: self.toggle())
        self.root.bind("<r>", lambda _: self.reset())

    # ── Entry point ──────────────────────────────────────────────────────

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    PomodoroApp().run()
