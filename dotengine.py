"""
Dot-matrix / ASCII engine shared by play.py (live window) and render.py (mp4 file).

DotEngine turns each video frame into a grid of glowing dots (or ASCII glyphs):
dot size + brightness follow the footage, colour is kept and boosted.
Timeline: assemble-in intro -> video -> dissolve into text + heart -> fade.
"""
import math
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

LEVELS = 32


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def find_font(candidates, size):
    for name in candidates:
        for d in (r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu", "/Library/Fonts"):
            p = os.path.join(d, name)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()


class DotEngine:
    def __init__(self, video, width, height, style="dots", cols=None, start=4.3, intro=1.3, outro=4.5,
                 gain=1.2, bloom=0.55, mono=None, text="I Love You", seed=7, margin=0.96,
                 crop=(0.31, 0.70), floor=0.12):
        self.style, self.gain, self.bloom, self.text = style, gain, bloom, text
        self.crop, self.floor = crop, floor
        np.random.seed(seed)

        self.cap = cv2.VideoCapture(video)
        if not self.cap.isOpened():
            raise SystemExit(f"cannot open {video}")
        self.FPS = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.START_F = int(start * self.FPS)
        self.NFRAMES = max(1, int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)) - self.START_F)
        self.VW, self.VH = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.VIDEO_DUR = self.NFRAMES / self.FPS
        self.start = start

        # a 9:16 stage fitted inside the window (phone: fills; laptop: centred column);
        # the grid covers the stage, the eye band of the clip sits across its middle rows
        self.W, self.H = width, height
        # the whole window is the stage; the eye band fills it (width-limited portrait, height-limited landscape)
        band_aspect = self.VW / (self.VH * (crop[1] - crop[0]))
        band_w = int(min(self.W * margin, self.H * margin * band_aspect))
        cols = cols or max(60, min(170, round(band_w / (8 if style == "dots" else 6))))
        self.CELL = max(3, band_w // cols)
        self.COLS = band_w // self.CELL
        self.ROWS = int(self.H * margin) // self.CELL
        self.BAND_ROWS = max(2, min(self.ROWS, int(round(self.COLS / band_aspect))))
        self.BAND_Y0 = (self.ROWS - self.BAND_ROWS) // 2
        self.GRID_W, self.GRID_H = self.COLS * self.CELL, self.ROWS * self.CELL
        self.X0, self.Y0 = (self.W - self.GRID_W) // 2, (self.H - self.GRID_H) // 2

        self.SPRITES = self._dot_sprites() if style == "dots" else self._ascii_sprites()
        self.MONO = None
        if mono:
            h = mono.lstrip("#")
            self.MONO = np.array([int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)], np.float32) / 255.0  # BGR

        # timeline
        self.INTRO, self.OUTRO, self.DISSOLVE = intro, outro, 1.6
        self.TOTAL = self.VIDEO_DUR + outro
        R, C = self.ROWS, self.COLS
        self.delay = np.clip(0.55 * np.linspace(0, 1, R)[:, None] + 0.45 * np.random.rand(R, C), 0, 1)
        self.scatter = np.random.rand(R, C)
        self.phase = np.random.rand(R, C) * 2 * math.pi
        self.TXT_LVL, self.TXT_COL = self._text_target()
        self.last = None            # (level, colour) of the last analysed video frame

    # ------------------------------------------------------------------ sprites
    def _dot_sprites(self):
        ss, cell = 4, self.CELL
        big = cell * ss
        out = np.zeros((LEVELS, cell, cell), np.float32)
        for i in range(LEVELS):
            t = i / (LEVELS - 1)
            r = 0.55 * math.pow(t, 0.9) * cell * ss                 # level 0 = nothing (black)
            img = np.zeros((big, big), np.float32)
            cv2.circle(img, (big // 2, big // 2), int(round(r)), 1.0, -1, lineType=cv2.LINE_AA)
            out[i] = cv2.resize(img, (cell, cell), interpolation=cv2.INTER_AREA)
        return out

    def _ascii_sprites(self):
        cell = self.CELL
        ramp = " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$"
        font = find_font(["consola.ttf", "cour.ttf", "DejaVuSansMono.ttf"], int(cell * 1.25))
        out = np.zeros((LEVELS, cell, cell), np.float32)
        for i in range(LEVELS):
            ch = ramp[int(i / (LEVELS - 1) * (len(ramp) - 1))]
            im = Image.new("L", (cell, cell), 0)
            d = ImageDraw.Draw(im)
            bbox = d.textbbox((0, 0), ch, font=font)
            d.text(((cell - (bbox[2] + bbox[0])) / 2, (cell - (bbox[3] + bbox[1])) / 2), ch, fill=255, font=font)
            out[i] = np.asarray(im, np.float32) / 255.0
        return out

    # ------------------------------------------------------------------ text target
    def _text_target(self):
        GW, GH, R, C = self.GRID_W, self.GRID_H, self.ROWS, self.COLS
        im = Image.new("L", (GW, GH), 0)
        d = ImageDraw.Draw(im)
        size = int(min(GW * 0.19, GH * 0.12))
        font = find_font(["BRUSHSCI.TTF", "segoesc.ttf", "ITCKRIST.TTF", "DejaVuSans-Bold.ttf"], size)
        bbox = d.textbbox((0, 0), self.text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        d.text(((GW - tw) / 2 - bbox[0], GH * 0.46 - th / 2 - bbox[1]), self.text, fill=255, font=font)
        hs = size * 0.028
        hx, hy = GW / 2, GH * 0.46 + th * 0.95
        pts = []
        for k in range(200):
            t = k / 200 * 2 * math.pi
            x = 16 * math.sin(t) ** 3
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            pts.append((hx + x * hs, hy - y * hs))
        d.polygon(pts, fill=255)
        mask = np.asarray(im, np.float32) / 255.0
        lvl = np.clip(cv2.resize(mask, (C, R), interpolation=cv2.INTER_AREA) * 1.4, 0, 1)
        heart_top = (hy - 13 * hs) / GH
        yy = np.linspace(0, 1, R)[:, None]
        xx = np.linspace(0, 1, C)[None, :]
        colour = np.zeros((R, C, 3), np.float32)
        colour[..., 2] = 1.0
        colour[..., 1] = 0.55 + 0.35 * np.sin(xx * math.pi) + 0 * yy
        colour[..., 0] = 0.55 + 0.3 * np.cos(xx * math.pi * 1.2) + 0 * yy
        heart = (yy > heart_top - 0.01) & (lvl > 0.05)
        if self.MONO is not None:
            colour[~heart] = self.MONO
        colour[heart] = (0.45, 0.2, 1.0)
        return lvl, colour

    # ------------------------------------------------------------------ per frame
    def analyse(self, frame_bgr):
        y0, y1 = int(self.crop[0] * self.VH), int(self.crop[1] * self.VH)
        band = cv2.resize(frame_bgr[y0:y1], (self.COLS, self.BAND_ROWS), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        small = np.zeros((self.ROWS, self.COLS, 3), np.float32)
        small[self.BAND_Y0:self.BAND_Y0 + self.BAND_ROWS] = band
        lum = 0.114 * small[..., 0] + 0.587 * small[..., 1] + 0.299 * small[..., 2]
        lifted = np.clip((lum - self.floor) / (1 - self.floor), 0, 1)             # below the floor -> black
        level = np.clip(np.power(lifted, 0.8) * self.gain * (1.25 if self.style == "ascii" else 1.0), 0, 1)
        if self.MONO is not None:
            colour = np.broadcast_to(self.MONO, small.shape).copy()
        else:
            mean = small.mean(axis=2, keepdims=True)
            sat = np.clip(mean + (small - mean) * 1.4, 0, 1)
            chroma = sat / np.maximum(sat.max(axis=2, keepdims=True), 0.03)
            value = np.clip(0.22 + 0.95 * np.power(lum, 0.7), 0, 1)[..., None]
            white = (smoothstep(0.8, 1.0, lum) * 0.5)[..., None]
            colour = (chroma * (1 - white) + white) * value
        return level, colour

    def compose(self, level, colour):
        """uint8 / OpenCV path: fast enough for a live window."""
        if not hasattr(self, "_sprites_u8"):
            self._sprites_u8 = np.clip(self.SPRITES * 255.0, 0, 255).astype(np.uint8)
            self._canvas = np.zeros((self.H, self.W, 3), np.uint8)
        GW, GH, cell = self.GRID_W, self.GRID_H, self.CELL
        idx = np.clip((level * (LEVELS - 1)).round().astype(np.int32), 0, LEVELS - 1)
        grey = self._sprites_u8[idx].transpose(0, 2, 1, 3).reshape(GH, GW)          # (GH, GW) uint8
        col = cv2.resize(np.clip(colour * 255.0, 0, 255).astype(np.uint8), (GW, GH), interpolation=cv2.INTER_NEAREST)
        grid = cv2.multiply(col, cv2.cvtColor(grey, cv2.COLOR_GRAY2BGR), scale=1.0 / 255.0)
        if self.bloom > 0:                                          # cheap bloom: blur a quarter-size copy
            small = cv2.resize(grid, (GW // 4, GH // 4), interpolation=cv2.INTER_AREA)
            k = max(3, cell | 1)
            small = cv2.GaussianBlur(small, (k, k), 0)
            glow = cv2.resize(small, (GW, GH), interpolation=cv2.INTER_LINEAR)
            grid = cv2.addWeighted(grid, 1.0, glow, self.bloom, 0)
        canvas = self._canvas
        canvas[self.Y0:self.Y0 + GH, self.X0:self.X0 + GW] = grid
        return canvas

    def frame_at(self, t, video_frame):
        """t: seconds on the output timeline; video_frame: BGR frame or None (reuse the last one)."""
        if video_frame is not None:
            self.last = self.analyse(video_frame)
        if self.last is None:
            return np.zeros((self.H, self.W, 3), np.uint8)
        level, colour = self.last

        if t < self.INTRO:
            a = smoothstep(0, 0.35, t / self.INTRO - self.delay + 0.35)
            level = np.clip(level * a * (1.0 + 0.12 * np.sin(a * math.pi)), 0, 1)
        if t > self.VIDEO_DUR:
            u = (t - self.VIDEO_DUR) / self.DISSOLVE
            mix = smoothstep(0, 0.6, u - self.scatter * 0.4 + 0.4)
            shimmer = 0.86 + 0.14 * np.sin((t - self.VIDEO_DUR) * 3.0 + self.phase)
            level = level * (1 - mix) + self.TXT_LVL * shimmer * mix
            colour = colour * (1 - mix[..., None]) + self.TXT_COL * mix[..., None]
            level = level * float(np.clip((self.TOTAL - t) / 0.8, 0, 1))
        return self.compose(np.clip(level, 0, 1), np.clip(colour, 0, 1))

    # ------------------------------------------------------------------ video access
    def seek(self, n):
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.START_F + max(0, min(n, self.NFRAMES - 1)))

    def read(self):
        ok, f = self.cap.read()
        return f if ok else None

    def grab(self):
        return self.cap.grab()
