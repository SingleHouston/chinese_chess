"""程序化合成象棋吃子/将军/胜利音效（楚汉厮杀风格），输出到 res/

用法: python tools/make_sfx.py
生成:
  capture_rook.wav     车 - 战车冲撞（木裂 + 低沉碾压）
  capture_horse.wav    马 - 战马冲杀（马蹄疾驰 + 嘶鸣）
  capture_elephant.wav 象 - 巨象践踏（重踏 + 低吼）
  capture_advisor.wav  士 - 挥剑斩杀（破空 + 轻金属）
  capture_soldier.wav  兵 - 短兵相接（金属碰撞双响）
  capture_king.wav     将 - 主帅陨落（大锣 + 战鼓）
  check.wav            将军 - 战鼓示警双连击
  victory.wav          胜利 - 凯旋号角
炮的吃子音沿用现有爆炸声 Pass.wav（即 capture_cannon，无需生成）。
所有样本: 22050Hz 单声道 16bit，tanh 软限幅 + 淡入淡出防爆音。
"""
import math
import os
import random
import struct
import wave

SR = 22050
RES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "res")


def _write(path, buf):
    peak = max(1, max(abs(s) for s in buf))
    buf = [int(s / peak * 32767 * 0.85) for s in buf]
    fin = max(1, int(SR * 0.001))
    for k in range(fin):
        buf[k] = int(buf[k] * (k / fin))
    fout = max(1, int(SR * 0.012))
    n = len(buf)
    for k in range(fout):
        buf[n - 1 - k] = int(buf[n - 1 - k] * (k / fout))
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", s) for s in buf))
    print("生成", os.path.basename(path))


def _lp_noise(n, alpha, seed):
    """一阶低通白噪声（压掉刺耳高频）"""
    rng = random.Random(seed)
    out = [0.0] * n
    lp = 0.0
    for i in range(n):
        lp += alpha * ((rng.random() * 2 - 1) - lp)
        out[i] = lp
    return out


def _thump(buf, t0, sr, dur=0.06, f0=120, f1=60, amp=0.7, noise_amp=0.4, seed=1):
    """鼓/踏击：指数降调正弦 + 低通噪声瞬态"""
    n0 = int(t0 * sr)
    nd = int(dur * sr)
    noise = _lp_noise(nd, 0.22, seed)
    for i in range(nd):
        if n0 + i >= len(buf):
            break
        t = i / sr
        k = t / dur
        freq = f1 + (f0 - f1) * math.exp(-t / (dur * 0.35))
        phase = 2 * math.pi * (f1 * t + (f0 - f1) * (dur * 0.35) * (1 - math.exp(-t / (dur * 0.35))))
        body = math.sin(phase) * math.exp(-t / (dur * 0.55)) * amp
        click = noise[i] * math.exp(-t / 0.006) * noise_amp
        buf[n0 + i] += math.tanh(body + click)


def _clang(buf, t0, sr, base, partials=(1, 2.76, 5.40, 8.93), dur=0.25, amp=0.5):
    """金属撞击：非谐波分音快速衰减 + 锐噪声瞬态"""
    n0 = int(t0 * sr)
    nd = int(dur * sr)
    noise = _lp_noise(nd, 0.45, 7)
    for i in range(nd):
        if n0 + i >= len(buf):
            break
        t = i / sr
        s = 0.0
        for j, p in enumerate(partials):
            s += (amp / (j + 1)) * math.sin(2 * math.pi * base * p * t) \
                * math.exp(-t / (dur * (0.5 - j * 0.08)))
        s += noise[i] * math.exp(-t / 0.003) * amp * 0.8
        buf[n0 + i] += math.tanh(s)


def _brass_note(buf, t0, dur, freq, sr, amp=0.42, vibrato=True):
    """号角单音：锯齿谐波堆叠 + 起承转包络 + 轻颤音"""
    n0 = int(t0 * sr)
    nd = int(dur * sr)
    for i in range(nd):
        if n0 + i >= len(buf):
            break
        t = i / sr
        vib = 1.0 + (0.006 * math.sin(2 * math.pi * 5.5 * t) if vibrato and t > 0.1 else 0.0)
        s = 0.0
        for h in range(1, 9):
            s += (1.0 / h) * math.sin(2 * math.pi * freq * vib * h * t)
        attack = min(t / 0.03, 1.0)
        release = min((dur - t) / 0.07, 1.0)
        buf[n0 + i] += math.tanh(s * amp) * 0.8 * attack * max(0.0, release)


def make_rook(path):
    """车：战车冲撞——木质碎裂 + 车轮低沉碾压"""
    n = int(SR * 0.55)
    buf = [0.0] * n
    noise = _lp_noise(n, 0.10, 11)
    for i in range(n):
        t = i / SR
        crack = noise[i] * math.exp(-t / 0.020) * 0.9
        rumble = (0.55 * math.sin(2 * math.pi * 55 * t)
                  + 0.30 * math.sin(2 * math.pi * 82 * t)) \
            * math.exp(-t / 0.22) * (0.75 + 0.25 * math.sin(2 * math.pi * 7 * t))
        snap = 0.30 * math.sin(2 * math.pi * 220 * t) * math.exp(-max(0.0, t - 0.02) / 0.03) if t > 0.02 else 0.0
        buf[i] = math.tanh(crack + rumble + snap)
    _write(path, buf)


def make_horse(path):
    """马：战马冲杀——四声马蹄疾驰（哒-哒-哒-踏）+ 短嘶鸣"""
    n = int(SR * 0.75)
    buf = [0.0] * n
    for k, (t0, amp) in enumerate(((0.0, 0.5), (0.12, 0.5), (0.24, 0.55), (0.40, 0.8))):
        _thump(buf, t0, SR, dur=0.05, f0=140, f1=70, amp=amp, noise_amp=0.5, seed=20 + k)
    # 嘶鸣：900->500Hz 降调 + 25Hz 颤音 + 30Hz 颤幅，音量压低
    n0, nd = int(0.34 * SR), int(0.38 * SR)
    for i in range(nd):
        if n0 + i >= n:
            break
        t = i / SR
        k = t / 0.38
        freq = 900 - 400 * k
        vib = 1 + 0.04 * math.sin(2 * math.pi * 25 * t)
        s = sum((1 / h) * math.sin(2 * math.pi * freq * vib * h * t) for h in range(1, 7))
        trem = 0.7 + 0.3 * math.sin(2 * math.pi * 30 * t)
        env = min(t / 0.03, (0.38 - t) / 0.10, 1.0)
        buf[n0 + i] += math.tanh(s * 0.22 * trem) * max(0.0, env)
    _write(path, buf)


def make_elephant(path):
    """象：巨象践踏——重踏 + 低频怒吼"""
    n = int(SR * 0.60)
    buf = [0.0] * n
    _thump(buf, 0.0, SR, dur=0.16, f0=85, f1=42, amp=0.9, noise_amp=0.5, seed=31)
    n0, nd = int(0.08 * SR), int(0.45 * SR)
    for i in range(nd):
        if n0 + i >= n:
            break
        t = i / SR
        freq = 120 - 35 * (t / 0.45)
        growl = 0.65 + 0.35 * math.sin(2 * math.pi * 18 * t)
        s = (0.5 * math.sin(2 * math.pi * freq * t)
             + 0.25 * math.sin(2 * math.pi * freq * 2 * t)
             + 0.12 * math.sin(2 * math.pi * freq * 3 * t)) * growl
        env = min(t / 0.05, (0.45 - t) / 0.15, 1.0)
        buf[n0 + i] += math.tanh(s * 0.6) * max(0.0, env)
    _write(path, buf)


def make_advisor(path):
    """士：挥剑斩杀——破空挥砍 + 轻金属收尾"""
    n = int(SR * 0.42)
    buf = [0.0] * n
    nd = int(0.16 * SR)
    rng = random.Random(41)
    lp = 0.0
    for i in range(nd):  # 挥砍：低通系数随时间增大 -> 音高上扬的破空声
        alpha = 0.05 + 0.45 * (i / nd)
        lp += alpha * ((rng.random() * 2 - 1) - lp)
        env = math.sin(math.pi * i / nd) ** 1.5
        buf[i] += lp * env * 2.2
    _clang(buf, 0.16, SR, 520, partials=(1, 2.32, 3.71, 5.12), dur=0.22, amp=0.42)
    _write(path, buf)


def make_soldier(path):
    """兵：短兵相接——两声金属碰撞"""
    n = int(SR * 0.38)
    buf = [0.0] * n
    _clang(buf, 0.0, SR, 700, dur=0.16, amp=0.55)
    _clang(buf, 0.14, SR, 640, dur=0.20, amp=0.42)
    _write(path, buf)


def make_king(path):
    """将：主帅陨落——大锣长鸣 + 战鼓重击"""
    n = int(SR * 0.95)
    buf = [0.0] * n
    _thump(buf, 0.0, SR, dur=0.12, f0=150, f1=55, amp=0.7, noise_amp=0.4, seed=51)
    for i in range(n):  # 大锣：非谐波分音 + 微差拍，长尾衰减
        t = i / SR
        s = 0.0
        for j, p in enumerate((1, 2.09, 3.44, 4.74)):
            f = 196 * p
            s += (0.5 / (j + 1)) * (
                math.sin(2 * math.pi * f * t) + 0.6 * math.sin(2 * math.pi * f * 1.008 * t)
            ) * math.exp(-t / 0.45)
        buf[i] += math.tanh(s)
    _write(path, buf)


def make_check(path):
    """将军：战鼓示警双连击（第二击带锣边）"""
    n = int(SR * 0.55)
    buf = [0.0] * n
    _thump(buf, 0.0, SR, dur=0.10, f0=180, f1=70, amp=0.85, noise_amp=0.5, seed=61)
    _thump(buf, 0.22, SR, dur=0.12, f0=180, f1=65, amp=0.95, noise_amp=0.5, seed=62)
    _clang(buf, 0.22, SR, 880, partials=(1, 1.51), dur=0.18, amp=0.20)
    _write(path, buf)


def make_victory(path):
    """胜利：凯旋号角 do-mi-sol-do，尾音长鸣"""
    n = int(SR * 2.2)
    buf = [0.0] * n
    C4, E4, G4, C5 = 261.63, 329.63, 392.00, 523.25
    _brass_note(buf, 0.00, 0.18, C4, SR)
    _brass_note(buf, 0.18, 0.18, E4, SR)
    _brass_note(buf, 0.36, 0.18, G4, SR)
    _brass_note(buf, 0.54, 0.28, C5, SR)
    _brass_note(buf, 0.86, 1.15, C5, SR)          # 长音收尾
    _brass_note(buf, 0.86, 1.15, G4, SR, amp=0.22)  # 五度和声垫音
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
