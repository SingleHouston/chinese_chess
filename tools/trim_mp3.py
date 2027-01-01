"""用 pygame 解码 mp3，裁剪最响片段并转存为 wav（无需 ffmpeg）

用法: python tools/trim_mp3.py <in.mp3> <out.wav> <秒数>
在 44100Hz/16bit/立体声 混音器格式下解码，按 RMS 找最响窗口，加淡入淡出。
"""
import math
import os
import struct
import sys
import wave

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
from pygame import mixer

RATE, CH = 44100, 2


def main(src, dst, seconds):
    pygame.init()
    mixer.init(RATE, -16, CH)
    raw = mixer.Sound(src).get_raw()
    samples = list(struct.unpack(f"<{len(raw) // 2}h", raw))

    win = int(seconds * RATE)
    frames = len(samples) // CH
    if frames <= win:
        start = 0
    else:
        hop = max(1, int(RATE * 0.05))
        best, start = -1.0, 0
        pos = 0
        while pos + win <= frames:
            e = 0.0
            for i in range(pos * CH, (pos + win) * CH, CH * 8):  # 抽样估能量
                e += samples[i] * samples[i]
            if e > best:
                best, start = e, pos
            pos += hop
    out = samples[start * CH:(start + win) * CH]

    peak = max(1, max(abs(s) for s in out))
    out = [int(s / peak * 32767 * 0.92) for s in out]
    fin = int(RATE * 0.01)
    for k in range(fin):
        for c in range(CH):
            out[k * CH + c] = int(out[k * CH + c] * (k / fin))
    fout = int(RATE * 0.15)
    total = len(out) // CH
    for k in range(fout):
        for c in range(CH):
            idx = (total - 1 - k) * CH + c
            out[idx] = int(out[idx] * (k / fout))

    with wave.open(dst, "w") as w:
        w.setnchannels(CH)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", s) for s in out))
    pygame.quit()
    print(f"{os.path.basename(dst)}  {seconds}s  (起点 {start / RATE:.2f}s)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]))
