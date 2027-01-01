"""把下载的音效素材裁剪/混合成游戏用的吃子/将军/胜利音效

素材来源（Mixkit 免费音效，https://mixkit.co/license/#sfxFree 可商用）:
  2729 Very old war tank        -> 车（战车碾压）
  2458 Horse fast gallop        -> 马（马蹄飞奔）
  2464 Horse stallion neigh     -> 马（嘶鸣，叠加在蹄声上）
  1775 Aggressive beast roar    -> 象（猛兽怒吼）
  2795 Sword slash swoosh       -> 士（挥剑斩杀）
  2168 Sword slashes in battle  -> 兵（短兵相接）
  1068 Long clock gong          -> 将（大锣长鸣）
  351  Drums of war call        -> 将军（战鼓）+ 将的底鼓
  2292 Orchestra triumphant     -> 胜利（凯旋号角）

用法: python tools/prepare_sfx.py <素材目录>
素材为 44100Hz 立体声 16bit wav（Mixkit {id}.wav 下载格式），
输出到 res/，统一裁剪到最响的 1~2 秒片段并加淡入淡出。
"""
import math
import os
import struct
import sys
import wave

RES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "res")


def read_wav(path):
    """读取 PCM wav（16/24/32bit 整型）-> (channels, rate, [16bit samples 交织])"""
    with wave.open(path) as w:
        ch, sw, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw == 2:
        return ch, rate, list(struct.unpack(f"<{n * ch}h", raw))
    if sw == 3:  # 24bit -> 去低字节转 16bit
        out = []
        for i in range(0, n * ch * 3, 3):
            out.append(struct.unpack("<h", raw[i + 1:i + 3])[0])
        return ch, rate, out
    if sw == 4:  # 32bit 整型 -> 右移 16 位
        data = struct.unpack(f"<{n * ch}i", raw)
        return ch, rate, [s >> 16 for s in data]
    raise ValueError(f"{path}: 不支持的采样宽度 {sw}")


def write_wav(path, ch, rate, samples):
    peak = max(1, max(abs(s) for s in samples))
    samples = [int(s / peak * 32767 * 0.92) for s in samples]
    n = len(samples)
    fin = max(1, int(rate * 0.01))
    for k in range(fin):
        for c in range(ch):
            idx = k * ch + c
            samples[idx] = int(samples[idx] * (k / fin))
    fout = max(1, int(rate * 0.08))
    frames = n // ch
    for k in range(fout):
        for c in range(ch):
            idx = (frames - 1 - k) * ch + c
            samples[idx] = int(samples[idx] * (k / fout))
    with wave.open(path, "w") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    dur = frames / rate
    print(f"生成 {os.path.basename(path)}  {dur:.2f}s")


def loudest_window(samples, ch, rate, win_s):
    """返回最响窗口的起始采样帧"""
    win = int(win_s * rate)
    frames = len(samples) // ch
    if frames <= win:
        return 0
    hop = max(1, int(rate * 0.05))
    best, best_pos = -1.0, 0
    # 先粗算整窗能量，再滑窗
    energy = 0.0
    for i in range(0, win * ch, ch * 4):  # 抽样加速
        energy += samples[i] * samples[i]
    pos = 0
    while pos + win <= frames:
        if energy > best:
            best, best_pos = energy, pos
        # 滑动：减去头部 hop，加上新 hop（抽样近似，重新累计简单起见按段重算）
        nxt = pos + hop
        if nxt + win > frames:
            break
        energy = 0.0
        for i in range(nxt * ch, (nxt + win) * ch, ch * 4):
            energy += samples[i] * samples[i]
        pos = nxt
    return best_pos


def trim(samples, ch, rate, start_frame, win_s):
    win = int(win_s * rate)
    return samples[start_frame * ch:(start_frame + win) * ch]


def overlay(base, layer, ch, base_weight=1.0, layer_weight=0.8):
    """把 layer 叠加到 base 开头（长度取 base）"""
    out = base[:]
    n = min(len(base), len(layer))
    for i in range(n):
        out[i] = int(base[i] * base_weight + layer[i] * layer_weight)
    return out


def main(src_dir):
    jobs = []

    ch, rate, s = read_wav(os.path.join(src_dir, "2729.wav"))
    p = loudest_window(s, ch, rate, 2.0)
    jobs.append(("capture_rook.wav", ch, rate, trim(s, ch, rate, p, 2.0)))          # 车

    ch, rate, gallop = read_wav(os.path.join(src_dir, "2458.wav"))
    p = loudest_window(gallop, ch, rate, 2.0)
    horse = trim(gallop, ch, rate, p, 2.0)
    _, _, neigh = read_wav(os.path.join(src_dir, "2464.wav"))
    p2 = loudest_window(neigh, ch, rate, 1.2)
    horse = overlay(horse, trim(neigh, ch, rate, p2, 1.2), ch, 1.0, 0.7)
    jobs.append(("capture_horse.wav", ch, rate, horse))                              # 马

    ch, rate, s = read_wav(os.path.join(src_dir, "1775.wav"))
    p = loudest_window(s, ch, rate, 1.8)
    jobs.append(("capture_elephant.wav", ch, rate, trim(s, ch, rate, p, 1.8)))      # 象

    ch, rate, s = read_wav(os.path.join(src_dir, "2795.wav"))
    jobs.append(("capture_advisor.wav", ch, rate, trim(s, ch, rate, 0, 1.5)))       # 士

    ch, rate, s = read_wav(os.path.join(src_dir, "2168.wav"))
    p = loudest_window(s, ch, rate, 2.0)
    jobs.append(("capture_soldier.wav", ch, rate, trim(s, ch, rate, p, 2.0)))       # 兵

    ch, rate, gong = read_wav(os.path.join(src_dir, "1068.wav"))
    p = loudest_window(gong, ch, rate, 2.0)
    king = trim(gong, ch, rate, p, 2.0)
    _, _, drums = read_wav(os.path.join(src_dir, "351.wav"))
    p2 = loudest_window(drums, ch, rate, 2.0)
    king = overlay(king, trim(drums, ch, rate, p2, 2.0), ch, 1.0, 0.55)
    jobs.append(("capture_king.wav", ch, rate, king))                                # 将

    ch, rate, s = read_wav(os.path.join(src_dir, "351.wav"))
    p = loudest_window(s, ch, rate, 1.8)
    jobs.append(("check.wav", ch, rate, trim(s, ch, rate, p, 1.8)))                 # 将军

    ch, rate, s = read_wav(os.path.join(src_dir, "2292.wav"))
    jobs.append(("victory.wav", ch, rate, trim(s, ch, rate, 0, 4.0)))               # 胜利

    for name, c, r, samples in jobs:
        write_wav(os.path.join(RES_DIR, name), c, r, samples)
    print("全部完成 ->", RES_DIR)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sfx_tmp")
