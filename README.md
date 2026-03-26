# 🍅 PomPom Timer

A minimal, always-on-top Pomodoro timer for Windows with media control.

![Python](https://img.shields.io/badge/Python-3.8+-blue?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

## Features

- **Always-on-top** circular OSD overlay — stays visible while you work
- **Draggable** — position it anywhere on your screen
- **3 modes**: Focus (25 min), Short Break (5 min), Long Break (15 min)
- **Auto-cycling**: Focus → Short Break → Focus → ... → Long Break after 4 pomodoros
- **Session tracking** with visual dots (4 pomodoros = 1 cycle)
- **Chime sound** when time's up (generated via Web Audio — no external files)
- **Media control** — auto-plays/pauses your music (Spotify, YouTube, etc.) during focus sessions
- **Visual flash** notification on completion
- **Progress ring** around the timer
- **Right-click menu** for quick access to all controls
- **Keyboard shortcut**: Space to start/pause

## Screenshot

```
     🍅
   ╭─────╮
   │ 25:00│
   │ Focus│
   │ ● ○ ○ ○│
   │▶ START│
   ╰─────╯
```

## Getting Started

### Requirements

- Python 3.8+
- Windows 10/11 (uses `winsound` and media key simulation)
- No external dependencies — pure stdlib!

### Run

```bash
python pompom.py
```

### Usage

| Action | How |
|--------|-----|
| **Start/Pause** | Click the START button or press `Space` |
| **Drag** | Click and drag anywhere on the timer |
| **Switch mode** | Right-click → select mode |
| **Reset** | Right-click → Reset |
| **Skip** | Right-click → Skip |
| **Toggle music** | Right-click → Music: ON/OFF |
| **Close** | Right-click → Close |

### Media Control

1. Open your music in Spotify, YouTube, or any media player
2. Start playing, then **pause** it
3. Right-click PomPom → toggle **Music: ON**
4. PomPom will **play** your music when a focus session starts and **pause** it when the timer ends or you pause the session

This works by sending the system `Play/Pause` media key — no API keys or authentication needed.

## How It Works

PomPom uses Python's built-in `tkinter` for the UI, `winsound` for the chime, and `ctypes` to simulate the Windows media key for music control. The chime is procedurally generated as a WAV file using sine and triangle waves — no audio files required.

## License

MIT — do whatever you want with it.
