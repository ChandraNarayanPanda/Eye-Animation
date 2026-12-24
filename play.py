"""
LIVE dot-matrix player — run it and the dots assemble the video on screen, with the song.

  python play.py                 # fullscreen, dots
  python play.py --style ascii   # ASCII characters
  python play.py --window        # windowed instead of fullscreen
  python play.py --loop          # play again when it ends

Keys:  ESC / Q quit    R restart    SPACE pause
"""
import argparse
import ctypes
import os
import subprocess
import sys
import time

import cv2

from dotengine import DotEngine

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--input", default="video/eye.mp4")
ap.add_argument("--style", choices=["dots", "ascii"], default="dots")
ap.add_argument("--text", default="I Love You")
ap.add_argument("--start", type=float, default=4.3, help="seconds trimmed from the clip start (0 keeps the lyric cards)")
ap.add_argument("--cols", type=int, default=None)
ap.add_argument("--gain", type=float, default=1.2)
ap.add_argument("--bloom", type=float, default=0.55)
ap.add_argument("--mono", default="ffffff", help="dot colour (hex); 'video' keeps the footage colours")
ap.add_argument("--audio", default=None, help="song file instead of the clip's own sound")
ap.add_argument("--mute", action="store_true")
ap.add_argument("--window", action="store_true", help="windowed mode")
ap.add_argument("--loop", action="store_true")
args = ap.parse_args()

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
os.makedirs("output", exist_ok=True)

# ---------------------------------------------------------------- screen size
try:
    u32 = ctypes.windll.user32
    u32.SetProcessDPIAware()
    SW, SH = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
except Exception:
    SW, SH = 1280, 720
if args.window:
    SH = int(SH * 0.85)
    SW = int(SH * 9 / 16)

engine = DotEngine(args.input, SW, SH, style=args.style, cols=args.cols, start=args.start,
                   gain=args.gain, bloom=args.bloom, mono=None if args.mono == "video" else args.mono,
                   text=args.text, margin=0.97)
print(f"grid {engine.COLS}x{engine.ROWS} ({engine.COLS*engine.ROWS:,} {args.style}), cell {engine.CELL}px, "
      f"{engine.TOTAL:.1f}s")

# ---------------------------------------------------------------- audio (built-in Windows player, no deps)
WAV = None
if not args.mute:
    try:
        import imageio_ffmpeg
        src = args.audio or args.input
        WAV = os.path.abspath(os.path.join("output", "_audio.wav"))
        if not os.path.exists(WAV) or os.path.getmtime(WAV) < os.path.getmtime(src):
            cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error"]
            if not args.audio:
                cmd += ["-ss", f"{args.start:.3f}"]
            cmd += ["-i", src, "-t", f"{engine.TOTAL:.3f}", "-vn",
                    "-af", f"afade=t=in:st=0:d=0.8,afade=t=out:st={engine.TOTAL-1.8:.2f}:d=1.8",
                    "-ac", "2", "-ar", "44100", WAV]
            subprocess.run(cmd, check=True)
    except Exception as e:                      # no audio is not fatal
        print("audio unavailable:", e)
        WAV = None

try:
    import winsound
except ImportError:
    winsound = None


def audio_start():
    if WAV and winsound:
        winsound.PlaySound(WAV, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


def audio_stop():
    if winsound:
        winsound.PlaySound(None, winsound.SND_PURGE)


# ---------------------------------------------------------------- window
WIN = "dots"
cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
if args.window:
    cv2.resizeWindow(WIN, SW, SH)
else:
    cv2.setWindowProperty(WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)


def play_once():
    engine.seek(0)
    engine.last = None
    cur = -1                      # index of the video frame currently decoded
    frame = None
    paused, pause_t0 = False, 0.0
    audio_start()
    t0 = time.perf_counter()
    while True:
        if paused:
            key = cv2.waitKey(30) & 0xFF
            if key == ord(" "):
                paused = False
                t0 += time.perf_counter() - pause_t0   # (audio stays off after a pause; press R to restart with sound)
            elif key in (27, ord("q")):
                return "quit"
            elif key == ord("r"):
                return "restart"
            continue

        t = time.perf_counter() - t0
        if t >= engine.TOTAL:
            return "done"
        want = min(int(t * engine.FPS), engine.NFRAMES - 1)
        new = None
        while cur < want:          # catch up: decode only the frame we will show, skip the rest
            cur += 1
            if cur < want:
                engine.grab()
            else:
                new = engine.read()
        if new is not None:
            frame = new
        img = engine.frame_at(t, frame if new is not None else None)
        cv2.imshow(WIN, img)
        key = cv2.waitKey(1) & 0xFF
        if key in (27, ord("q")):
            return "quit"
        if key == ord("r"):
            return "restart"
        if key == ord(" "):
            paused, pause_t0 = True, time.perf_counter()
            audio_stop()
        if cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
            return "quit"


while True:
    result = play_once()
    audio_stop()
    if result == "quit" or (result == "done" and not args.loop):
        break
cv2.destroyAllWindows()
