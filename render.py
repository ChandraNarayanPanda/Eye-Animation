"""
Render the dot-matrix / ASCII video to an MP4 file (for posting). For the live window use play.py.

  python render.py                              # dots -> output/eye_dots.mp4
  python render.py --style ascii
  python render.py --audio song.mp3
  python render.py --text "I Love You"
  python render.py --preview 6.0                # one frame at t=6s -> output/preview.png
"""
import argparse
import os
import subprocess
import sys
import time

import cv2

from dotengine import DotEngine

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--input", default="video/eye.mp4")
ap.add_argument("--out", default=None)
ap.add_argument("--style", choices=["dots", "ascii"], default="dots")
ap.add_argument("--audio", default=None)
ap.add_argument("--text", default="I Love You")
ap.add_argument("--width", type=int, default=1080)
ap.add_argument("--height", type=int, default=1920)
ap.add_argument("--cols", type=int, default=None)
ap.add_argument("--start", type=float, default=4.3, help="seconds trimmed from the clip start (0 keeps the lyric cards)")
ap.add_argument("--intro", type=float, default=1.3)
ap.add_argument("--outro", type=float, default=4.5)
ap.add_argument("--gain", type=float, default=1.2)
ap.add_argument("--bloom", type=float, default=0.55)
ap.add_argument("--mono", default=None)
ap.add_argument("--preview", type=float, default=None)
args = ap.parse_args()

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
os.makedirs("output", exist_ok=True)
if args.out is None:
    args.out = f"output/{os.path.splitext(os.path.basename(args.input))[0]}_{args.style}.mp4"

cap = cv2.VideoCapture(args.input)
W, H = args.width, args.height
if cap.get(cv2.CAP_PROP_FRAME_WIDTH) > cap.get(cv2.CAP_PROP_FRAME_HEIGHT) and W < H:
    W, H = H, W
cap.release()

eng = DotEngine(args.input, W, H, style=args.style, cols=args.cols, start=args.start, intro=args.intro,
                outro=args.outro, gain=args.gain, bloom=args.bloom, mono=args.mono, text=args.text)
print(f"input  {eng.VW}x{eng.VH} @ {eng.FPS:.2f} fps, {eng.NFRAMES} frames ({eng.VIDEO_DUR:.1f}s)")
print(f"output {W}x{H}, grid {eng.COLS}x{eng.ROWS} ({eng.COLS*eng.ROWS:,} {args.style}), cell {eng.CELL}px")

if args.preview is not None:
    t = float(args.preview)
    eng.seek(int(t * eng.FPS) if t < eng.VIDEO_DUR else eng.NFRAMES - 2)
    img = eng.frame_at(t, eng.read())
    cv2.imwrite("output/preview.png", img)
    print("wrote output/preview.png")
    sys.exit(0)

import imageio_ffmpeg
cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-stats",
       "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", f"{eng.FPS:.4f}", "-i", "pipe:0"]
if args.audio:
    cmd += ["-i", args.audio]
else:
    cmd += ["-ss", f"{args.start:.3f}", "-i", args.input]
cmd += ["-map", "0:v:0", "-map", "1:a?",
        "-af", f"afade=t=in:st=0:d=0.8,afade=t=out:st={eng.TOTAL-1.8:.2f}:d=1.8", "-c:a", "aac", "-b:a", "192k",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-t", f"{eng.TOTAL:.3f}", args.out]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

total = int(eng.TOTAL * eng.FPS)
t0 = time.time()
eng.seek(0)
for n in range(total):
    vf = eng.read() if n < eng.NFRAMES else None
    img = eng.frame_at(n / eng.FPS, vf)
    try:
        proc.stdin.write(img.tobytes())
    except BrokenPipeError:
        break
    if n % 30 == 0 or n == total - 1:
        el = time.time() - t0
        sys.stdout.write(f"\r  frame {n+1}/{total}  {el:5.1f}s  (~{(total-n-1)*el/max(n+1,1):4.0f}s left)   ")
        sys.stdout.flush()
proc.stdin.close()
proc.wait()
print(f"\n\n  done -> {args.out}  ({eng.TOTAL:.1f}s)\n")
