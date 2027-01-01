"""程序化合成象棋吃子/将军/胜利音效（楚汉厮杀风格），输出到 res/

用法: python tools/make_sfx.py
生成（时长 1~2 秒，浑厚有气势）:
  capture_rook.wav     车 - 战车冲撞（木裂 + 车轮碾压 + 二次撞击）
  capture_horse.wav    马 - 战马冲杀（马蹄疾驰由远及近 + 高亢嘶鸣）
  capture_elephant.wav 象 - 巨象践踏（双重踏 + 大地震颤 + 长吼）
  capture_advisor.wav  士 - 挥剑斩杀（破空长啸 + 金铁交鸣）
  capture_soldier.wav  兵 - 短兵相接（三连金属碰撞）
  capture_king.wav     将 - 主帅陨落（战鼓双击 + 大锣长鸣）
  check.wav            将军 - 战鼓三连击 + 铜锣（膛-膛-膛!）
  victory.wav          胜利 - 凯旋号角 + 战鼓助威
炮的吃子音沿用现有爆炸声 Pass.wav（即 capture_cannon，无需生成）。
所有样本: 22050Hz 单声道 16bit，tanh 软限幅 + 淡入淡出防爆音，
尾部统一叠加简易战场混响（多次延迟衰减回授）增强气势。
"""
import math
import os
import random
import struct
import wave

SR = 22050
RES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "res")


def _write(path, buf, reverb=True):
    if reverb:
        buf = _reverb(buf)
    peak = max(1, max(abs(s) for s in buf))
    buf = [int(s / peak * 32767 * 0.9) for s in buf]
    fin = max(1, int(SR * 0.001))
    for k in range(fin):
        buf[k] = int(buf[k] * (k / fin))
    fout = max(1, int(SR * 0.02))
    n = len(buf)
    for k in range(fout):
        buf[n - 1 - k] = int(buf[n - 1 - k] * (k / fout))
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", s) for s in buf))
    print("生成", os.path.basename(path))


def _reverb(buf, delay=0.085, decay=0.38, taps=3):
    """简易战场混响：多次延迟衰减回授，增加空间感与气势"""
    out = buf[:]
    d = int(SR * delay)
    amp = decay
    for _ in range(taps):
        for i in range(d, len(buf)):
            out[i] += buf[i - d] * amp
        d += int(SR * delay)
        amp *= decay
    return [math.tanh(s) for s in out]


def _lp_noise(n, alpha, seed):
    """一阶低通白噪声（压掉刺耳高频）"""
    rng = random.Random(seed)
    out = [0.0] * n
    lp = 0.0
    for i in range(n):
        lp += alpha * ((rng.random() * 2 - 1) - lp)
        out[i] = lp
    return out


def _thump(buf, t0, dur=0.08, f0=120, f1=55, amp=0.8, noise_amp=0.5, seed=1):
    """鼓/踏击：指数降调正弦 + 低通噪声瞬态"""
    n0 = int(t0 * SR)
    nd = int(dur * SR)
    noise = _lp_noise(nd, 0.22, seed)
    for i in range(nd):
        if n0 + i >= len(buf):
            break
        t = i / SR
        freq_phase = 2 * math.pi * (f1 * t + (f0 - f1) * (dur * 0.35)
                                    * (1 - math.exp(-t / (dur * 0.35))))
        body = math.sin(freq_phase) * math.exp(-t / (dur * 0.6)) * amp
        click = noise[i] * math.exp(-t / 0.006) * noise_amp
        buf[n0 + i] += math.tanh(body + click)


def _clang(buf, t0, base, partials=(1, 2.76, 5.40, 8.93), dur=0.4, amp=0.55):
    """金属撞击：非谐波分音衰减 + 锐噪声瞬态"""
    n0 = int(t0 * SR)
    nd = int(dur * SR)
    noise = _lp_noise(nd, 0.45, 7)
    for i in range(nd):
        if n0 + i >= len(buf):
            break
        t = i / SR
        s = 0.0
        for j, p in enumerate(partials):
            s += (amp / (j + 1)) * math.sin(2 * math.pi * base * p * t) \
                * math.exp(-t / (dur * (0.6 - j * 0.09)))
        s += noise[i] * math.exp(-t / 0.003) * amp * 0.9
        buf[n0 + i] += math.tanh(s)


def _brass_note(buf, t0, dur, freq, amp=0.45, vibrato=True):
    """号角单音：锯齿谐波堆叠 + 起承转包络 + 轻颤音"""
    n0 = int(t0 * SR)
    nd = int(dur * SR)
    for i in range(nd):
        if n0 + i >= len(buf):
            break
        t = i / SR
        vib = 1.0 + (0.006 * math.sin(2 * math.pi * 5.5 * t) if vibrato and t > 0.1 else 0.0)
        s = 0.0
        for h in range(1, 10):
            s += (1.0 / h) * math.sin(2 * math.pi * freq * vib * h * t)
        attack = min(t / 0.035, 1.0)
        release = min((dur - t) / 0.09, 1.0)
        buf[n0 + i] += math.tanh(s * amp) * 0.85 * attack * max(0.0, release)


def make_rook(path):
    """车：战车冲撞 1.2s——木质碎裂 + 车轮持续碾压 + 二次撞击"""
    n = int(SR * 1.2)
    buf = [0.0] * n
    noise = _lp_noise(n, 0.08, 11)
    for i in range(n):
        t = i / SR
        crack = noise[i] * math.exp(-t / 0.030) * 1.1
        rumble = (0.6 * math.sin(2 * math.pi * 48 * t)
                  + 0.35 * math.sin(2 * math.pi * 72 * t)) \
            * math.exp(-t / 0.45) * (0.7 + 0.3 * math.sin(2 * math.pi * 6.5 * t))
        buf[i] = math.tanh(crack + rumble)
    _thump(buf, 0.38, dur=0.14, f0=95, f1=42, amp=0.9, noise_amp=0.6, seed=12)
    _write(path, buf)


def make_horse(path):
    """马：战马冲杀 1.5s——马蹄由远及近六连疾驰 + 高亢嘶鸣"""
    n = int(SR * 1.5)
    buf = [0.0] * n
    # 马蹄：间隔渐短、力度渐强（冲锋加速）
    for k, t0 in enumerate((0.0, 0.15, 0.29, 0.42, 0.54, 0.65)):
        _thump(buf, t0, dur=0.055, f0=150, f1=70, amp=0.45 + 0.09 * k,
               noise_amp=0.55, seed=20 + k)
    # 嘶鸣：1000->450Hz 长降调 + 22Hz 颤音 + 30Hz 颤幅
    n0, nd = int(0.60 * SR), int(0.70 * SR)
    for i in range(nd):
        if n0 + i >= n:
            break
        t = i / SR
        k = t / 0.70
        freq = 1000 - 550 * k
        vib = 1 + 0.045 * math.sin(2 * math.pi * 22 * t)
        s = sum((1 / h) * math.sin(2 * math.pi * freq * vib * h * t) for h in range(1, 8))
        trem = 0.7 + 0.3 * math.sin(2 * math.pi * 30 * t)
        env = min(t / 0.06, (0.70 - t) / 0.18, 1.0)
        buf[n0 + i] += math.tanh(s * 0.38 * trem) * max(0.0, env)
    _write(path, buf)


def make_elephant(path):
    """象：巨象践踏 1.5s——双重踏 + 大地低频震颤 + 长吼"""
    n = int(SR * 1.5)
    buf = [0.0] * n
    _thump(buf, 0.0, dur=0.20, f0=85, f1=40, amp=1.0, noise_amp=0.6, seed=31)
    _thump(buf, 0.50, dur=0.22, f0=80, f1=38, amp=1.1, noise_amp=0.6, seed=32)
    for i in range(n):  # 大地震颤
        t = i / SR
        buf[i] += 0.45 * math.sin(2 * math.pi * 36 * t) * math.exp(-t / 0.55)
    n0, nd = int(0.15 * SR), int(1.05 * SR)  # 长吼：130->80Hz，16Hz 低吼调制
    for i in range(nd):
        if n0 + i >= n:
            break
        t = i / SR
        freq = 130 - 50 * (t / 1.05)
        growl = 0.6 + 0.4 * math.sin(2 * math.pi * 16 * t)
        s = (0.5 * math.sin(2 * math.pi * freq * t)
             + 0.28 * math.sin(2 * math.pi * freq * 2 * t)
             + 0.14 * math.sin(2 * math.pi * freq * 3 * t)) * growl
        env = min(t / 0.08, (1.05 - t) / 0.3, 1.0)
        buf[n0 + i] += math.tanh(s * 0.7) * max(0.0, env)
    _write(path, buf)


def make_advisor(path):
    """士：挥剑斩杀 1.2s——破空长啸 + 金铁交鸣双响"""
    n = int(SR * 1.2)
    buf = [0.0] * n
    nd = int(0.26 * SR)
    rng = random.Random(41)
    lp = 0.0
    for i in range(nd):  # 挥砍：低通系数渐增 -> 音高上扬的长破空
        alpha = 0.04 + 0.5 * (i / nd)
        lp += alpha * ((rng.random() * 2 - 1) - lp)
        env = math.sin(math.pi * i / nd) ** 1.4
        buf[i] += lp * env * 3.0
    _clang(buf, 0.24, 480, dur=0.55, amp=0.62)
    _clang(buf, 0.48, 620, partials=(1, 2.32, 3.71), dur=0.45, amp=0.38)
    _write(path, buf)


def make_soldier(path):
    """兵：短兵相接 1.2s——三连金属碰撞，一声重过一声"""
    n = int(SR * 1.2)
    buf = [0.0] * n
    _clang(buf, 0.0, 700, dur=0.35, amp=0.60)
    _clang(buf, 0.18, 640, dur=0.40, amp=0.52)
    _clang(buf, 0.42, 780, dur=0.55, amp=0.65)
    _write(path, buf)


def make_king(path):
    """将：主帅陨落 2.0s——战鼓双击 + 大锣长鸣"""
    n = int(SR * 2.0)
    buf = [0.0] * n
    _thump(buf, 0.0, dur=0.16, f0=150, f1=55, amp=0.85, noise_amp=0.5, seed=51)
    _thump(buf, 0.45, dur=0.18, f0=140, f1=50, amp=0.95, noise_amp=0.5, seed=52)
    for t0, gamp in ((0.0, 0.55), (0.45, 0.40)):  # 大锣双响：非谐波分音 + 微差拍长尾
        n0 = int(t0 * SR)
        for i in range(n - n0):
            t = i / SR
            s = 0.0
            for j, p in enumerate((1, 2.09, 3.44, 4.74)):
                f = 196 * p
                s += (gamp / (j + 1)) * (
                    math.sin(2 * math.pi * f * t)
                    + 0.6 * math.sin(2 * math.pi * f * 1.008 * t)
                ) * math.exp(-t / 0.85)
            buf[n0 + i] += math.tanh(s)
    _write(path, buf)


def make_check(path):
    """将军：战鼓三连击 + 铜锣收尾 1.3s（膛-膛-膛!）"""
    n = int(SR * 1.3)
    buf = [0.0] * n
    _thump(buf, 0.0, dur=0.13, f0=190, f1=70, amp=0.9, noise_amp=0.55, seed=61)
    _thump(buf, 0.26, dur=0.13, f0=190, f1=68, amp=0.95, noise_amp=0.55, seed=62)
    _thump(buf, 0.52, dur=0.18, f0=200, f1=62, amp=1.15, noise_amp=0.6, seed=63)
    _clang(buf, 0.52, 440, partials=(1, 2.09, 3.44), dur=0.6, amp=0.42)
    _write(path, buf)


def make_victory(path):
    """胜利：凯旋号角 2.4s——do-mi-sol-do + 战鼓助威 + 长音收尾"""
    n = int(SR * 2.4)
    buf = [0.0] * n
    C4, E4, G4, C5 = 261.63, 329.63, 392.00, 523.25
    _brass_note(buf, 0.00, 0.20, C4)
    _brass_note(buf, 0.20, 0.20, E4)
    _brass_note(buf, 0.40, 0.20, G4)
    _brass_note(buf, 0.60, 0.34, C5)
    _brass_note(buf, 1.05, 1.25, C5, amp=0.48)       # 长音收尾
    _brass_note(buf, 1.05, 1.25, G4, amp=0.26)       # 五度和声
    _brass_note(buf, 1.05, 1.25, E4, amp=0.18)       # 三度加厚
    _thump(buf, 0.0, dur=0.12, f0=160, f1=60, amp=0.55, noise_amp=0.4, seed=71)
    _thump(buf, 0.60, dur=0.12, f0=160, f1=60, amp=0.6, noise_amp=0.4, seed=72)
    _thump(buf, 1.05, dur=0.16, f0=170, f1=58, amp=0.7, noise_amp=0.45, seed=73)
    _write(path, buf)


def main():
    jobs = {
        "capture_rook.wav": make_rook,
        "capture_horse.wav": make_horse,
        "capture_elephant.wav": make_elephant,
        "capture_advisor.wav": make_advisor,
        "capture_soldier.wav": make_soldier,
        "capture_king.wav": make_king,
        "check.wav": make_check,
        "victory.wav": make_victory,
    }
    for filename, fn in jobs.items():
        fn(os.path.join(RES_DIR, filename))
    print("全部完成 ->", RES_DIR)


if __name__ == "__main__":
    main()
