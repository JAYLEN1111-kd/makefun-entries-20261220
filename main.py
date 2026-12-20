#!/usr/bin/env python3
"""World's Worst Guard Dog: The Snack Heist.

A proud, blissfully clueless guard dog happily helps a smug raccoon
burglar raid the kitchen counter. Pure standard library: hand-written
PNG encoder (zlib + struct) and scanline drawing primitives, rendered
at 2x and downsampled for anti-aliasing. No text anywhere in the image.
"""
import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024
SW, SH = W * SS, H * SS

# palette
INK = (58, 40, 34)
WALL = (250, 231, 195)
WALL_TILE = (238, 214, 172)
SKY = (150, 212, 240)
SKY_D = (110, 190, 230)
SUN = (255, 205, 66)
CAB = (46, 128, 128)
CAB_D = (34, 102, 104)
CAB_L = (74, 158, 152)
WOOD = (196, 132, 74)
WOOD_D = (160, 102, 52)
WOOD_L = (222, 166, 102)
FLOOR = (232, 196, 152)
FLOOR_D = (205, 164, 116)
DOG = (240, 178, 84)
DOG_L = (252, 214, 140)
DOG_D = (196, 122, 52)
EAR = (146, 84, 44)
CREAM = (255, 240, 214)
PINK = (248, 130, 150)
PINK_D = (226, 92, 118)
BLUSH = (250, 168, 150)
RED = (214, 64, 64)
GREY = (128, 134, 146)
GREY_D = (84, 90, 104)
GREY_L = (196, 200, 210)
MASK = (44, 46, 58)
COOKIE = (216, 154, 84)
COOKIE_D = (170, 110, 52)
CHIP = (96, 54, 30)
CHEESE = (252, 196, 64)
CHEESE_D = (226, 160, 40)
BAG = (70, 160, 200)
BAG_D = (48, 124, 164)
SACK = (168, 120, 76)
SACK_D = (134, 92, 54)
GLASS = (196, 232, 240)
WHITE = (255, 255, 255)
SHADOW = (214, 182, 138)
SHADOW_C = (30, 92, 94)
GREEN = (96, 176, 96)
HEART = (240, 96, 116)


class Canvas:
    def __init__(self):
        self.buf = bytearray(SW * SH * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        i = (y * SW + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    def rect(self, x, y, w, h, color):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
        for yy in range(y0, y1 + 1):
            self._span(yy, x0, x1, color)

    def rrect(self, x, y, w, h, r, color, outline=None, lw=6):
        if outline:
            self.rrect(x - lw, y - lw, w + 2 * lw, h + 2 * lw, r + lw, outline)
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, color)

    def ellipse(self, cx, cy, rx, ry, color, outline=None, lw=6):
        if outline:
            self.ellipse(cx, cy, rx + lw, ry + lw, outline)
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for yy in range(y0, y1 + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, int(cx - dx), int(cx + dx), color)

    def circle(self, cx, cy, r, color, outline=None, lw=6):
        self.ellipse(cx, cy, r, r, color, outline, lw)

    def poly(self, pts, color, outline=None, lw=6):
        sp = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in sp]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(sp)
        for yy in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x1, y1e = sp[i]
                x2, y2e = sp[(i + 1) % n]
                if y1e == y2e:
                    continue
                if (y1e <= yy < y2e) or (y2e <= yy < y1e):
                    xs.append(x1 + (yy - y1e) * (x2 - x1) / (y2e - y1e))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(xs[i]), int(xs[i + 1]), color)
        if outline:
            for i in range(n):
                x1, y1e = pts[i]
                x2, y2e = pts[(i + 1) % n]
                self.line(x1, y1e, x2, y2e, lw, outline)

    def rellipse(self, cx, cy, rx, ry, ang_deg, color, outline=None, lw=6):
        a = math.radians(ang_deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(40):
            t = 2 * math.pi * i / 40
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        if outline:
            big = []
            for i in range(40):
                t = 2 * math.pi * i / 40
                ex, ey = (rx + lw) * math.cos(t), (ry + lw) * math.sin(t)
                big.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.poly(big, outline)
        self.poly(pts, color)

    def line(self, x1, y1, x2, y2, w, color):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1
        nx, ny = -dy / length * w / 2, dx / length * w / 2
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
        self.circle(x1, y1, w / 2, color)
        self.circle(x2, y2, w / 2, color)

    def arc(self, cx, cy, r, a0, a1, w, color, ry=None):
        ry = r if ry is None else ry
        steps = max(8, int(abs(a1 - a0) / 6))
        prev = None
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            p = (cx + r * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], w, color)
            prev = p

    def heart(self, cx, cy, s, color):
        self.circle(cx - s * 0.45, cy - s * 0.25, s * 0.55, color)
        self.circle(cx + s * 0.45, cy - s * 0.25, s * 0.55, color)
        self.poly([(cx - s * 0.95, cy), (cx + s * 0.95, cy),
                   (cx, cy + s * 1.15)], color)

    def sparkle(self, cx, cy, s, color):
        self.poly([(cx, cy - s), (cx + s * 0.28, cy - s * 0.28),
                   (cx + s, cy), (cx + s * 0.28, cy + s * 0.28),
                   (cx, cy + s), (cx - s * 0.28, cy + s * 0.28),
                   (cx - s, cy), (cx - s * 0.28, cy - s * 0.28)], color)

    def cookie(self, cx, cy, r):
        self.circle(cx, cy, r, COOKIE, INK, 5)
        for dx, dy, cr in ((-0.4, -0.3, 0.16), (0.35, -0.45, 0.13),
                           (0.05, 0.1, 0.17), (-0.45, 0.4, 0.12),
                           (0.5, 0.35, 0.15), (-0.05, -0.65, 0.1)):
            self.circle(cx + dx * r, cy + dy * r, cr * r, CHIP)

    def downsample(self):
        out = bytearray(W * H * 3)
        buf = self.buf
        row = SW * 3
        for y in range(H):
            r0 = (2 * y) * row
            r1 = r0 + row
            o = y * W * 3
            for x in range(W):
                i = r0 + x * 6
                j = r1 + x * 6
                out[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) >> 2
                out[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4]) >> 2
                out[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5]) >> 2
                o += 3
        return bytes(out)


def draw(c):
    # ---------- kitchen background ----------
    c.rect(0, 0, 1024, 1024, WALL)
    # wall tiles
    for x in range(0, 1024, 128):
        c.rect(x, 0, 4, 640, WALL_TILE)
    for y in range(0, 640, 128):
        c.rect(0, y, 1024, 4, WALL_TILE)

    # window, top left, sunny morning
    c.rrect(56, 56, 300, 320, 18, SKY, INK, 7)
    c.circle(140, 140, 44, SUN, INK, 5)
    for a in range(0, 360, 45):
        rad = math.radians(a)
        c.line(140 + 58 * math.cos(rad), 140 + 58 * math.sin(rad),
               140 + 78 * math.cos(rad), 140 + 78 * math.sin(rad), 9, SUN)
    c.ellipse(268, 150, 62, 30, WHITE)
    c.ellipse(232, 132, 42, 28, WHITE)
    # hedge outside, clipped to the window by construction
    c.poly([(62, 376), (62, 330), (110, 306), (180, 322), (240, 300),
            (310, 320), (350, 336), (350, 376)], GREEN)
    c.rect(196, 56, 14, 320, WHITE)              # frame cross
    c.rect(56, 206, 300, 14, WHITE)
    c.rrect(56, 56, 300, 320, 18, (0, 0, 0)) if False else None
    c.line(56, 56, 356, 56, 12, INK)
    c.line(56, 376, 356, 376, 12, INK)
    c.line(56, 56, 56, 376, 12, INK)
    c.line(356, 56, 356, 376, 12, INK)
    # plant on the sill
    c.poly([(286, 376), (342, 376), (332, 420), (296, 420)], RED, INK, 5)
    for dx, dy in ((-18, -34), (0, -48), (18, -34), (-8, -22), (10, -24)):
        c.rellipse(314 + dx, 376 + dy, 13, 24, dx * 1.4, GREEN, INK, 4)

    # hanging cabinets, top right
    c.rrect(548, 48, 428, 252, 14, CAB, INK, 7)
    c.rect(756, 48, 8, 252, CAB_D)
    c.rrect(576, 76, 152, 196, 10, CAB_L, CAB_D, 5)
    c.rrect(792, 76, 156, 196, 10, CAB_L, CAB_D, 5)
    c.circle(716, 178, 11, SUN, INK, 4)
    c.circle(806, 178, 11, SUN, INK, 4)
    # little jars silhouettes on cabinet top edge shadow line
    c.rect(548, 300, 428, 14, SHADOW)

    # counter: wooden top, teal front
    c.rect(0, 612, 1024, 412, CAB)
    c.rect(0, 612, 1024, 412, CAB)  # base
    for x in (40, 380, 700):
        c.rrect(x, 712, 284, 250, 12, CAB_L, CAB_D, 6)
    for x in (182, 522, 842):
        c.rrect(x - 44, 736, 88, 16, 8, SUN, INK, 4)
    c.rect(0, 584, 1024, 44, WOOD, )
    c.rect(0, 584, 1024, 12, WOOD_L)
    c.line(0, 584, 1024, 584, 7, INK)
    c.line(0, 628, 1024, 628, 7, INK)
    for x in range(60, 1024, 170):               # wood grain
        c.line(x, 606, x + 90, 606, 5, WOOD_D)

    # wall shelf with storage jars, centre (clear of both characters)
    c.rrect(392, 196, 150, 16, 6, WOOD, INK, 5)
    c.rrect(402, 122, 40, 76, 9, GLASS, INK, 5)
    c.rrect(398, 106, 48, 20, 7, RED, INK, 4)
    c.cookie(422, 164, 15)
    c.rrect(452, 134, 36, 64, 9, (250, 214, 150), INK, 5)
    c.rrect(448, 118, 44, 20, 7, CAB, INK, 4)
    c.circle(470, 168, 12, (250, 150, 60))
    c.rrect(498, 126, 38, 72, 9, GLASS, INK, 5)
    c.rrect(494, 110, 46, 20, 7, SUN, INK, 4)
    c.circle(517, 158, 13, RED)
    c.circle(517, 182, 11, (250, 150, 60))

    # ---------- raccoon thief on the counter (right) ----------
    c.ellipse(792, 596, 150, 20, SHADOW)         # shadow on counter
    # loot sack slung behind it, snacks poking out of the top
    c.ellipse(898, 478, 68, 88, SACK, INK, 7)
    c.poly([(856, 418), (940, 418), (914, 362), (880, 362)], SACK_D, INK, 6)
    c.cookie(884, 356, 28)
    c.poly([(916, 372), (962, 342), (966, 396)], CHEESE, INK, 5)
    c.circle(940, 368, 8, CHEESE_D)
    c.line(862, 430, 936, 430, 12, SACK_D)
    c.arc(898, 500, 40, 20, 160, 7, SACK_D, ry=30)
    # big banded tail: ink silhouette first, then unoutlined colour bands
    tail_curve = [(924, 584, 36), (946, 550, 35), (962, 514, 35),
                  (970, 476, 34), (972, 438, 33), (966, 400, 32),
                  (952, 364, 31), (930, 334, 29), (900, 314, 27)]
    for tx, ty, tr in tail_curve:
        c.circle(tx, ty, tr + 6, INK)
    for i, (tx, ty, tr) in enumerate(tail_curve):
        col = GREY if i % 2 == 0 else GREY_D
        c.circle(tx, ty, tr, col)
    # body & belly
    c.ellipse(788, 492, 96, 104, GREY, INK, 7)
    c.ellipse(772, 516, 58, 72, GREY_L)
    # feet on the counter
    c.ellipse(716, 588, 42, 18, GREY_D, INK, 5)
    c.ellipse(838, 588, 42, 18, GREY_D, INK, 5)
    # head
    c.poly([(700, 330), (716, 262), (764, 312)], GREY, INK, 6)   # ears
    c.poly([(852, 330), (838, 262), (792, 312)], GREY, INK, 6)
    c.poly([(716, 318), (724, 284), (748, 310)], PINK)
    c.poly([(838, 318), (830, 284), (806, 310)], PINK)
    c.ellipse(776, 366, 94, 84, GREY, INK, 7)
    c.ellipse(776, 402, 58, 46, GREY_L)                          # muzzle
    # burglar mask across the eyes
    c.rellipse(776, 352, 96, 34, -4, MASK)
    c.line(688, 340, 650, 322, 10, MASK)                          # mask ties
    c.line(864, 340, 902, 318, 10, MASK)
    # smug half-lidded eyes inside the mask
    for ex in (736, 816):
        c.ellipse(ex, 354, 17, 13, WHITE)
        c.circle(ex + 5, 356, 7, INK)
        c.rect(ex - 18, 338, 36, 10, MASK)
    # nose + self-satisfied grin
    c.ellipse(776, 392, 16, 11, INK)
    c.arc(776, 396, 34, 15, 150, 8, INK, ry=26)
    c.poly([(792, 424), (806, 424), (799, 442)], WHITE, INK, 3)  # fang
    c.ellipse(700, 408, 20, 12, BLUSH)
    c.ellipse(852, 408, 20, 12, BLUSH)
    # arms hugging a giant cookie
    c.line(716, 470, 668, 516, 44, INK)
    c.line(716, 470, 668, 516, 32, GREY)
    c.cookie(648, 540, 58)
    c.ellipse(676, 512, 26, 20, GREY_D, INK, 5)                  # paw on cookie
    c.line(842, 462, 884, 420, 44, INK)                          # other arm to sack
    c.line(842, 462, 884, 420, 32, GREY)
    c.ellipse(888, 416, 24, 19, GREY_D, INK, 5)

    # cookies spilling across the counter toward the raccoon
    c.cookie(556, 566, 30)
    c.cookie(610, 580, 24)

    # ---------- the world's worst guard dog (front, big) ----------
    c.ellipse(330, 986, 250, 30, SHADOW_C)
    # wagging tail: curved, with one soft motion arc by the tip
    c.arc(88, 692, 56, 148, 252, 9, DOG_D)
    for (x1, y1, x2, y2, w) in ((172, 836, 112, 762, 56),
                                (112, 762, 76, 686, 48)):
        c.line(x1, y1, x2, y2, w + 14, INK)
    for (x1, y1, x2, y2, w) in ((172, 836, 112, 762, 56),
                                (112, 762, 76, 686, 48)):
        c.line(x1, y1, x2, y2, w, DOG)
    c.circle(72, 676, 29, CREAM, INK, 6)
    # hind legs & feet
    c.ellipse(196, 892, 66, 96, DOG, INK, 7)
    c.ellipse(452, 892, 66, 96, DOG, INK, 7)
    c.ellipse(182, 972, 62, 26, DOG_L, INK, 6)
    c.ellipse(466, 972, 62, 26, DOG_L, INK, 6)
    for fx in (158, 188, 442, 472):
        c.line(fx, 956, fx, 980, 6, DOG_D)
    # chubby proud body, chest puffed out
    c.ellipse(326, 756, 168, 196, DOG, INK, 8)
    c.ellipse(326, 790, 104, 142, CREAM)
    c.ellipse(216, 700, 44, 60, DOG_D)           # spot
    # left front leg giving an enthusiastic thumbs-up-ish wave
    c.line(196, 700, 104, 612, 76, INK)
    c.line(196, 700, 104, 612, 58, DOG)
    c.ellipse(98, 600, 40, 46, DOG_L, INK, 6)
    for dx in (-22, 0, 22):
        c.line(98 + dx, 566, 98 + dx, 590, 7, DOG_D)
    # right front leg stretched up, proudly presenting a cookie
    c.line(446, 692, 566, 566, 80, INK)
    c.line(446, 692, 566, 566, 62, DOG)
    c.cookie(596, 528, 46)
    c.ellipse(566, 560, 38, 32, DOG_L, INK, 6)
    for dx in (-18, 4, 24):
        c.line(566 + dx, 536, 566 + dx, 556, 6, DOG_D)
    # collar with a plain round tag
    c.arc(326, 560, 118, 18, 162, 34, INK, ry=86)
    c.arc(326, 560, 118, 18, 162, 22, RED, ry=86)
    c.circle(326, 656, 24, SUN, INK, 5)
    c.circle(326, 656, 10, WOOD_L)
    # floppy ears
    c.rellipse(188, 452, 52, 118, 18, EAR, INK, 7)
    c.rellipse(464, 452, 52, 118, -18, EAR, INK, 7)
    c.rellipse(196, 470, 28, 84, 18, DOG_D)
    c.rellipse(456, 470, 28, 84, -18, DOG_D)
    # big happy head
    c.ellipse(326, 440, 158, 146, DOG, INK, 8)
    c.ellipse(326, 330, 96, 52, DOG_L)           # forehead sheen
    c.ellipse(420, 386, 40, 52, DOG_D)           # patch over one eye
    # blissfully closed crescent eyes + raised brows
    c.arc(258, 440, 34, 195, 345, 13, INK, ry=26)
    c.arc(396, 440, 34, 195, 345, 13, INK, ry=26)
    c.arc(258, 396, 36, 205, 335, 10, EAR, ry=22)
    c.arc(396, 396, 36, 205, 335, 10, EAR, ry=22)
    # muzzle, nose, huge grin, tongue lolling out
    c.ellipse(326, 518, 92, 66, CREAM, INK, 6)
    c.ellipse(326, 482, 38, 27, INK)
    c.ellipse(312, 472, 13, 8, WHITE)
    c.line(326, 508, 326, 528, 8, INK)
    c.arc(282, 520, 46, 10, 140, 10, INK, ry=38)
    c.arc(372, 520, 46, 40, 170, 10, INK, ry=38)
    c.rellipse(368, 580, 34, 52, -14, PINK, INK, 6)
    c.line(374, 542, 384, 606, 7, PINK_D)
    c.ellipse(214, 512, 30, 18, BLUSH)
    c.ellipse(440, 512, 30, 18, BLUSH)
    for dx, dy in ((-52, 506), (-38, 522), (52, 506), (38, 522)):
        c.circle(326 + dx, dy, 4, DOG_D)

    # joy sparkles & hearts: he adores his new best friend
    c.heart(540, 392, 26, HEART)
    c.heart(596, 322, 19, HEART)
    c.heart(492, 300, 16, HEART)
    c.sparkle(150, 500, 26, SUN)
    c.sparkle(668, 250, 22, SUN)
    c.sparkle(512, 258, 17, SUN)

    # escaped loot on the floor: cookies, cheese, and a dropped chip bag
    c.cookie(632, 952, 26)
    c.cookie(700, 978, 20)
    c.poly([(738, 984), (818, 984), (818, 936)], CHEESE, INK, 5)
    c.circle(792, 968, 8, CHEESE_D)
    c.circle(806, 950, 6, CHEESE_D)
    c.poly([(862, 988), (874, 856), (896, 874), (918, 852), (940, 874),
            (958, 858), (966, 988)], BAG, INK, 6)
    c.ellipse(914, 926, 30, 26, WHITE)
    c.cookie(914, 926, 16)
    c.line(870, 972, 960, 972, 7, BAG_D)
    c.line(876, 884, 954, 884, 7, BAG_D)


def write_png(path, pixels):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    canvas = Canvas()
    draw(canvas)
    pixels = canvas.downsample()
    os.makedirs("/output", exist_ok=True)
    size = write_png("/output/entry.png", pixels)
    print(f"wrote /output/entry.png {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
