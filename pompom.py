"""
PomPom Timer — Cute always-on-top Pomodoro OSD for Windows.
Usage: python pompom.py
Drag the window to reposition. Right-click for mode menu.
"""

import tkinter as tk
import math
import threading
import struct
import wave
import tempfile
import os

import ctypes

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False


# ── Media key simulation (Windows) ─────────────────────
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

def press_media_play_pause():
    """Send the system Play/Pause media key (works with Spotify, YouTube, etc.)."""
    ctypes.windll.user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, KEYEVENTF_EXTENDEDKEY, 0)
    ctypes.windll.user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)

# ── Config ──────────────────────────────────────────────
MODES = {
    "focus":       {"duration": 25 * 60, "label": "Focus",       "bg": "#FF6B6B", "accent": "#FF4757", "ring": "#FFE0E0"},
    "short_break": {"duration":  5 * 60, "label": "Short Break", "bg": "#51CF66", "accent": "#40C057", "ring": "#D3F9D8"},
    "long_break":  {"duration": 15 * 60, "label": "Long Break",  "bg": "#339AF0", "accent": "#228BE6", "ring": "#D0EBFF"},
}

WINDOW_SIZE = 220
RING_PADDING = 18
RING_WIDTH = 10


# ── Sound generation ────────────────────────────────────
def _generate_chime_wav(path):
    """Generate a cute ascending chime as a .wav file."""
    sample_rate = 44100
    duration_per_note = 0.25
    frequencies = [523.25, 659.25, 783.99, 1046.50]  # C5 E5 G5 C6
    samples = []

    for freq in frequencies:
        n_samples = int(sample_rate * duration_per_note)
        for i in range(n_samples):
            t = i / sample_rate
            envelope = math.exp(-3.0 * t / duration_per_note)
            # Mix sine + softer triangle for warmth
            val = math.sin(2 * math.pi * freq * t) * 0.6
            val += (2.0 * abs(2.0 * (freq * t % 1) - 1.0) - 1.0) * 0.15
            val *= envelope
            samples.append(int(val * 32767 * 0.7))

    # Tail silence
    samples.extend([0] * int(sample_rate * 0.15))

    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def play_chime():
    """Play the chime sound in a background thread."""
    def _play():
        tmp = os.path.join(tempfile.gettempdir(), "pompom_chime.wav")
        if not os.path.exists(tmp):
            _generate_chime_wav(tmp)
        if HAS_WINSOUND:
            winsound.PlaySound(tmp, winsound.SND_FILENAME | winsound.SND_ASYNC)
        else:
            os.system(f'aplay "{tmp}" &>/dev/null &')
    threading.Thread(target=_play, daemon=True).start()


# ── App ─────────────────────────────────────────────────
class PomPomTimer:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("PomPom")
        self.root.overrideredirect(True)          # No title bar
        self.root.attributes("-topmost", True)     # Always on top
        self.root.attributes("-alpha", 0.92)       # Slight transparency
        self.root.configure(bg="#FF6B6B")

        # Center on screen, near top-right
        screen_w = self.root.winfo_screenwidth()
        x = screen_w - WINDOW_SIZE - 30
        y = 30
        self.root.geometry(f"{WINDOW_SIZE}x{WINDOW_SIZE}+{x}+{y}")

        # Make window round-ish on Windows 11
        self.root.attributes("-transparentcolor", "#010101")

        # State
        self.mode = "focus"
        self.total_seconds = MODES[self.mode]["duration"]
        self.remaining = self.total_seconds
        self.running = False
        self.timer_id = None
        self.pomodoro_count = 0
        self.music_enabled = False   # Toggle via right-click menu
        self.media_playing = False   # Track if we started playback

        # Drag state
        self._drag_x = 0
        self._drag_y = 0

        self._build_ui()
        self._update_display()

    def _build_ui(self):
        cfg = MODES[self.mode]

        # Canvas fills the whole window
        self.canvas = tk.Canvas(
            self.root, width=WINDOW_SIZE, height=WINDOW_SIZE,
            bg="#010101", highlightthickness=0, bd=0
        )
        self.canvas.pack()

        # Draw background circle
        pad = 2
        self.bg_circle = self.canvas.create_oval(
            pad, pad, WINDOW_SIZE - pad, WINDOW_SIZE - pad,
            fill=cfg["bg"], outline=cfg["accent"], width=2
        )

        # Ring background (track)
        self._draw_ring_bg()

        # Progress arc (drawn dynamically)
        self.arc_id = None

        # Mascot
        self.mascot = self.canvas.create_text(
            WINDOW_SIZE // 2, 48,
            text="🍅", font=("Segoe UI Emoji", 22), fill="white"
        )

        # Time display
        self.time_text = self.canvas.create_text(
            WINDOW_SIZE // 2, WINDOW_SIZE // 2 + 2,
            text="25:00", font=("Segoe UI", 30, "bold"), fill="white"
        )

        # Label
        self.label_text = self.canvas.create_text(
            WINDOW_SIZE // 2, WINDOW_SIZE // 2 + 32,
            text=cfg["label"], font=("Segoe UI", 9, "bold"), fill="white",
            stipple=""  # placeholder
        )

        # Session dots
        self._draw_dots()

        # Start/Pause button area (bottom)
        self.btn_text = self.canvas.create_text(
            WINDOW_SIZE // 2, WINDOW_SIZE - 32,
            text="▶  START", font=("Segoe UI", 10, "bold"), fill="white"
        )

        # Single click handler — distinguishes drag from click via movement threshold
        self._dragged = False
        self.canvas.bind("<ButtonPress-1>", self._drag_start)
        self.canvas.bind("<B1-Motion>", self._drag_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Button-3>", self._show_menu)

    def _draw_ring_bg(self):
        """Draw the faint ring track."""
        p = RING_PADDING
        self.canvas.create_oval(
            p, p, WINDOW_SIZE - p, WINDOW_SIZE - p,
            outline="white", width=RING_WIDTH, stipple="gray25"  # faint
        )

    def _draw_progress(self):
        """Draw the progress arc."""
        if self.arc_id:
            self.canvas.delete(self.arc_id)

        if self.total_seconds == 0:
            return

        fraction = 1.0 - (self.remaining / self.total_seconds)
        extent = fraction * 360

        if extent < 1:
            return

        p = RING_PADDING
        self.arc_id = self.canvas.create_arc(
            p, p, WINDOW_SIZE - p, WINDOW_SIZE - p,
            start=90, extent=-extent,
            outline=MODES[self.mode]["ring"],
            width=RING_WIDTH, style="arc"
        )

    def _draw_dots(self):
        """Draw 4 session dots near the bottom."""
        self.dot_ids = []
        dot_y = WINDOW_SIZE - 55
        total_w = 4 * 8 + 3 * 6  # 4 dots of 8px, 3 gaps of 6px
        start_x = (WINDOW_SIZE - total_w) / 2

        for i in range(4):
            x = start_x + i * 14
            fill = "white" if i < (self.pomodoro_count % 4) else ""
            outline = "white"
            d = self.canvas.create_oval(
                x, dot_y, x + 8, dot_y + 8,
                fill=fill, outline=outline, width=1.5
            )
            self.dot_ids.append(d)

    def _update_dots(self):
        for i, d in enumerate(self.dot_ids):
            fill = "white" if i < (self.pomodoro_count % 4) else ""
            self.canvas.itemconfig(d, fill=fill)

    def _update_display(self):
        m, s = divmod(self.remaining, 60)
        self.canvas.itemconfig(self.time_text, text=f"{m:02d}:{s:02d}")
        self._draw_progress()
        self.root.title(f"PomPom — {m:02d}:{s:02d}")

    def _apply_mode_style(self):
        cfg = MODES[self.mode]
        self.root.configure(bg=cfg["bg"])
        self.canvas.itemconfig(self.bg_circle, fill=cfg["bg"], outline=cfg["accent"])
        self.canvas.itemconfig(self.label_text, text=cfg["label"])

    def _set_mode(self, mode_key, auto_start=False):
        self.mode = mode_key
        cfg = MODES[mode_key]
        self.total_seconds = cfg["duration"]
        self.remaining = self.total_seconds
        self.running = False
        if self.timer_id:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None

        self._apply_mode_style()
        self.canvas.itemconfig(self.btn_text, text="▶  START")
        self._update_display()

        if auto_start:
            self.root.after(800, self.toggle_timer)

    # ── Timer ──

    def toggle_timer(self):
        if self.running:
            self.running = False
            if self.timer_id:
                self.root.after_cancel(self.timer_id)
                self.timer_id = None
            self.canvas.itemconfig(self.btn_text, text="▶  START")
            # Pause music when user pauses focus timer
            if self.music_enabled and self.media_playing and self.mode == "focus":
                press_media_play_pause()
                self.media_playing = False
        else:
            # Cancel any stale scheduled tick before starting fresh
            if self.timer_id:
                self.root.after_cancel(self.timer_id)
                self.timer_id = None
            self.running = True
            self.canvas.itemconfig(self.btn_text, text="⏸  PAUSE")
            # Play music when focus starts
            if self.music_enabled and not self.media_playing and self.mode == "focus":
                press_media_play_pause()
                self.media_playing = True
            self._tick()

    def _tick(self):
        if not self.running:
            return

        if self.remaining <= 0:
            self.running = False
            self.canvas.itemconfig(self.btn_text, text="▶  START")
            self._on_complete()
            return

        self.remaining -= 1
        self._update_display()
        self.timer_id = self.root.after(1000, self._tick)

    def _on_complete(self):
        # Pause music before chime so the chime is audible
        if self.music_enabled and self.media_playing:
            press_media_play_pause()
            self.media_playing = False
        play_chime()
        self._flash(0)

        if self.mode == "focus":
            self.pomodoro_count += 1
            self._update_dots()
            if self.pomodoro_count % 4 == 0:
                self.root.after(1800, lambda: self._set_mode("long_break", auto_start=True))
            else:
                self.root.after(1800, lambda: self._set_mode("short_break", auto_start=True))
        else:
            self.root.after(1800, lambda: self._set_mode("focus", auto_start=True))

    def _flash(self, count):
        """Flash the window opacity to draw attention."""
        if count >= 6:
            self.root.attributes("-alpha", 0.92)
            return
        alpha = 0.4 if count % 2 == 0 else 0.92
        self.root.attributes("-alpha", alpha)
        self.root.after(250, lambda: self._flash(count + 1))

    # ── Interaction ──

    def _on_release(self, event):
        """Handle button release — only toggle if it wasn't a drag."""
        if self._dragged:
            return
        # Check if click is near the bottom button text
        bx, by = WINDOW_SIZE // 2, WINDOW_SIZE - 32
        if abs(event.x - bx) < 55 and abs(event.y - by) < 14:
            self.toggle_timer()

    def _show_menu(self, event):
        menu = tk.Menu(self.root, tearoff=0, font=("Segoe UI", 10))
        menu.add_command(label="🍅  Focus (25 min)", command=lambda: self._set_mode("focus"))
        menu.add_command(label="☕  Short Break (5 min)", command=lambda: self._set_mode("short_break"))
        menu.add_command(label="🌴  Long Break (15 min)", command=lambda: self._set_mode("long_break"))
        menu.add_separator()
        menu.add_command(label="↺   Reset", command=lambda: self._set_mode(self.mode))
        menu.add_command(label="⏭   Skip", command=self._skip)
        menu.add_separator()
        music_label = "🎵  Music: ON" if self.music_enabled else "🎵  Music: OFF"
        menu.add_command(label=music_label, command=self._toggle_music)
        menu.add_separator()
        menu.add_command(label="✕   Close", command=self.root.destroy)
        menu.tk_popup(event.x_root, event.y_root)

    def _toggle_music(self):
        self.music_enabled = not self.music_enabled
        # If we just enabled music and focus is already running, start playback
        if self.music_enabled and self.running and self.mode == "focus" and not self.media_playing:
            press_media_play_pause()
            self.media_playing = True
        # If we just disabled music and it's playing, pause it
        elif not self.music_enabled and self.media_playing:
            press_media_play_pause()
            self.media_playing = False

    def _skip(self):
        self.remaining = 0
        if self.running:
            pass  # tick will catch it
        else:
            self._on_complete()

    def _drag_start(self, event):
        self._drag_x = event.x
        self._drag_y = event.y
        self._dragged = False

    def _drag_motion(self, event):
        dx = event.x - self._drag_x
        dy = event.y - self._drag_y
        if abs(dx) > 3 or abs(dy) > 3:
            self._dragged = True
        x = self.root.winfo_x() + dx
        y = self.root.winfo_y() + dy
        self.root.geometry(f"+{x}+{y}")

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = PomPomTimer()
    app.run()
