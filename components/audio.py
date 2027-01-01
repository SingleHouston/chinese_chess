import math
import os
import random
import tempfile
import threading

from pygame import mixer

RES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "res")
WOOD_MOVE_SAMPLES = ("wood_move.wav", "wood_move_2.wav", "wood_move_3.wav")  # 多种木质落子样本，播放时随机轮换

# 吃子音效：按攻方棋子区分（楚汉厮杀风格，真实录音；炮沿用爆炸声）
# 素材：Pixabay 参考音效对应的 Freesound 原版/同款（CC 协议，预览 HQ mp3）
CAPTURE_SAMPLES = {
    "C": "capture_cannon.wav",    # 炮 - 炮火轰鸣（原爆炸声）
    "R": "capture_rook.mp3",      # 车 - Car Crash with Glass (magnuswaker)，战车冲撞碎裂
    "H": "capture_horse.wav",     # 马 - horse galloping and neighing（裁剪 2.5s）
    "E": "capture_elephant.mp3",  # 象 - Elephant Trumpets Growls (D.jones)
    "A": "capture_advisor.wav",   # 士 - 弓箭近射命中 CompoundBow_CloseTarget（裁剪 2.0s）
    "S": "capture_soldier.wav",   # 兵 - 士兵集体喊杀 Warrior's Battle Chants（裁剪 3.0s）
    "K": "capture_king.wav",      # 将/帅 - 矮人战士怒吼 Grumpy Dwarf Warrior（裁剪 3.0s）
}
CHECK_SAMPLE = "check_cheer.wav"        # 将军 - 古代士兵集体欢呼（裁剪 2.5s）
VICTORY_SAMPLE = "victory_horn.mp3"     # 胜利 - 战争号角 (adharca war horn)
VICTORY_DRUMS_SAMPLE = "check.wav"      # 胜利垫音 - 战鼓 (Mixkit Drums of war call)
LOSE_CANDIDATES = ("gameover_voice.mp3", "lost.wav")  # 失败 - 低沉男声 Game Over


def synthesize_wood_move(path, seed=20261226, f0=172, f1=291, f2=455):
    """合成一个简短的木头棋盘落子音效并写入 wav，返回路径；失败返回 None

    要点：
    - 敲击瞬态用一阶低通平滑后的噪声，避免白噪声直接输出产生"嚓嚓"高频杂音
    - tanh 软限幅 + 1ms 淡入 + 8ms 淡出，避免削波和直流突变爆音
    """
    try:
        import struct
        import wave

        sr = 22050
        dur = 0.30
        n = int(sr * dur)
        rng = random.Random(seed)

        # 一阶低通白噪声 -> 木质敲击瞬态（压掉刺耳高频）
        noise = [0.0] * n
        lp = 0.0
        alpha = 0.16
        for i in range(n):
            lp += alpha * ((rng.random() * 2 - 1) - lp)
            noise[i] = lp

        buf = []
        for i in range(n):
            t = i / sr
            click = noise[i] * math.exp(-t / 0.004) * 0.55
            env_body = math.exp(-t / 0.05)
            body = (0.55 * math.sin(2 * math.pi * f0 * t)
                    + 0.28 * math.sin(2 * math.pi * f1 * t)
                    + 0.12 * math.sin(2 * math.pi * f2 * t)) * env_body
            knock = math.exp(-t / 0.010) * math.sin(2 * math.pi * f2 * 2 * t) * 0.22
            sample = math.tanh(click + 0.80 * body + knock)
            buf.append(int(sample * 32767 * 0.85))

        fin = max(1, int(sr * 0.001))   # 开头淡入，消除直流突变爆音
        for k in range(fin):
            buf[k] = int(buf[k] * (k / fin))
        fade = max(1, int(sr * 0.008))  # 结尾淡出
        for k in range(fade):
            buf[n - 1 - k] = int(buf[n - 1 - k] * (k / fade))

        with wave.open(path, "w") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(b"".join(struct.pack("<h", s) for s in buf))
        return path
    except Exception:
        return None


def synthesize_warning(path):
    """合成短促的"禁止操作"警告音（两声下降音，嘟-嘟）并写入 wav，失败返回 None"""
    try:
        import struct
        import wave

        sr = 22050
        dur = 0.26
        n = int(sr * dur)
        buf = []
        segments = [(0.0, 0.09, 392), (0.12, 0.21, 311)]
        for i in range(n):
            t = i / sr
            sample = 0.0
            for start, end, freq in segments:
                if start <= t <= end:
                    phase = 2 * math.pi * freq * (t - start)
                    tone = math.sin(phase) + 0.3 * math.sin(3 * phase)
                    edge = min((t - start) / 0.01, (end - t) / 0.02, 1.0)
                    sample += math.tanh(tone * 0.8) * 0.7 * max(0.0, edge)
            buf.append(int(sample * 32767 * 0.75))
        fade = max(1, int(sr * 0.01))
        for k in range(fade):
            buf[n - 1 - k] = int(buf[n - 1 - k] * (k / fade))
        with wave.open(path, "w") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(b"".join(struct.pack("<h", s) for s in buf))
        return path
    except Exception:
        return None


class AudioManager:
    def __init__(self):
        self.sound_start = None
        self.sound_pause = None
        self.sound_move = None
        self.sound_capture = None
        self.sound_lose_game = None
        self.sound_game_over = None
        self.music_loaded = False
        self.is_muted = False
        self.sound_warning = None
        self.sound_check = None
        self.sound_victory = None
        self.sound_victory_drums = None
        self._capture_sounds = {}
        self._wood_sounds = []
        self._wood_move_path = None
        self._wood_last_index = -1

        self.load_audio()

    def load_audio(self):
        """加载音频资源"""
        if not mixer.get_init():
            print("音频设备未初始化")
            return

        sound_files = {
            'sound_start': ("ReadyGo.WAV",),
            'sound_pause': ("Pause.wav",),
            'sound_move': ("DelLines.wav",),
            'sound_capture': ("Pass.wav",),
            'sound_lose_game': LOSE_CANDIDATES,
            'sound_game_over': ("GAMEOVER.WAV",),
        }
        for attr, candidates in sound_files.items():
            for filename in candidates:  # 按候选顺序加载第一个存在的
                path = os.path.join(RES_DIR, filename)
                if not os.path.isfile(path):
                    continue
                try:
                    setattr(self, attr, mixer.Sound(file=path))
                    break
                except Exception as exc:
                    print(f"音效加载失败({path}): {exc}")

        # 警告音：缺失时现场合成，保证可用
        warn_path = os.path.join(RES_DIR, "warning.wav")
        if not os.path.isfile(warn_path):
            warn_path = synthesize_warning(warn_path)
        if warn_path:
            try:
                self.sound_warning = mixer.Sound(file=warn_path)
            except Exception as exc:
                print(f"警告音加载失败: {exc}")

        # 分棋子吃子音效 + 将军 + 胜利号角
        for ptype, filename in CAPTURE_SAMPLES.items():
            try:
                self._capture_sounds[ptype] = mixer.Sound(
                    file=os.path.join(RES_DIR, filename))
            except Exception as exc:
                print(f"吃子音效加载失败({filename}): {exc}")
        for attr, filename in (("sound_check", CHECK_SAMPLE),
                               ("sound_victory", VICTORY_SAMPLE),
                               ("sound_victory_drums", VICTORY_DRUMS_SAMPLE)):
            try:
                setattr(self, attr, mixer.Sound(file=os.path.join(RES_DIR, filename)))
            except Exception as exc:
                print(f"音效加载失败({filename}): {exc}")

        self._load_wood_move_sounds()

        try:
            mixer.music.load(os.path.join(
                RES_DIR, "ChineseChess_Guzheng_BGM.wav"))
            self.music_loaded = True
        except Exception as exc:
            print(f"背景音乐加载失败: {exc}")

        self.set_volume(1.0)

    def _load_wood_move_sounds(self):
        """加载木头棋盘落子音效，支持多个样本便于随机播放；缺失时自动合成"""
        self._wood_sounds = []
        for filename in WOOD_MOVE_SAMPLES:
            path = os.path.join(RES_DIR, filename)
            if not os.path.isfile(path):
                continue
            try:
                self._wood_sounds.append(mixer.Sound(file=path))
                self._wood_move_path = path
            except Exception as exc:
                print(f"落子音效加载失败({path}): {exc}")

        if not self._wood_sounds:
            # 文件缺失或损坏时现场合成，保证落子音始终可用
            try:
                fd, path = tempfile.mkstemp(suffix="_wood_move.wav")
                os.close(fd)
                if synthesize_wood_move(path):
                    self._wood_move_path = path
                    self._wood_sounds.append(mixer.Sound(file=path))
            except Exception as exc:
                print(f"落子音效合成失败: {exc}")

    def set_volume(self, volume):
        """设置音量"""
        self.is_muted = volume == 0.0

        for sound in (self.sound_start, self.sound_pause, self.sound_move,
                      self.sound_capture, self.sound_lose_game, self.sound_game_over,
                      self.sound_warning, self.sound_check, self.sound_victory,
                      self.sound_victory_drums):
            if sound:
                sound.set_volume(volume)
        for sound in self._capture_sounds.values():
            if sound:
                sound.set_volume(volume)
        for sound in self._wood_sounds:
            if sound:
                sound.set_volume(volume)

        if mixer.get_init():
            mixer.music.set_volume(volume)

    def toggle_mute(self):
        """切换静音状态"""
        self.set_volume(0.0 if not self.is_muted else 1.0)

    def play_start(self):
        if self.sound_start:
            self.sound_start.play()

    def play_pause(self):
        if self.sound_pause:
            self.sound_pause.play()

    def play_move(self):
        """普通落子音效：木头棋盘落子声（吃子仍走 play_capture 的原有音效）"""
        if self._wood_sounds:
            idx = 0
            if len(self._wood_sounds) > 1 and self._wood_last_index >= 0:
                idx = random.randrange(len(self._wood_sounds) - 1)
                if idx >= self._wood_last_index:
                    idx += 1
            self._wood_last_index = idx
            self._wood_sounds[idx].play()
        elif self.sound_move:
            self.sound_move.play()

    def play_warning(self):
        """禁止操作提示音（反复棋/悔棋次数用完等）"""
        if self.sound_warning:
            self.sound_warning.play()

    def play_capture(self, piece_type=None):
        """吃子音效：按攻方棋子播放专属厮杀声；未知棋子回退通用音效"""
        sound = self._capture_sounds.get(piece_type)
        if sound is not None:
            sound.play()
        elif self.sound_capture:
            self.sound_capture.play()

    def capture_length(self, piece_type):
        """吃子音效时长（秒），用于将军音效的延迟对齐"""
        sound = self._capture_sounds.get(piece_type) or self.sound_capture
        return sound.get_length() if sound else 0.0

    def move_length(self):
        """普通落子音效时长（秒）"""
        if self._wood_sounds:
            return self._wood_sounds[0].get_length()
        return self.sound_move.get_length() if self.sound_move else 0.3

    def play_check(self):
        """将军示警（士兵欢呼）"""
        if self.sound_check:
            self.sound_check.play()

    def play_check_delayed(self, delay):
        """延迟播放将军音效（等吃子声结束后停顿 0.3s 再响）"""
        if not self.sound_check:
            return

        def _fire():
            if not self.is_muted and self.sound_check:
                self.sound_check.play()

        timer = threading.Timer(max(0.0, delay), _fire)
        timer.daemon = True
        timer.start()

    def play_victory(self):
        """胜利：战争号角 + 战鼓齐鸣"""
        if self.sound_victory:
            self.sound_victory.play()
        if self.sound_victory_drums:  # 战鼓与号角同响（war horn and drums）
            self.sound_victory_drums.play()

    def play_lose(self):
        if self.sound_lose_game:
            self.sound_lose_game.play()

    def play_game_over(self):
        if self.sound_game_over:
            self.sound_game_over.play()

    def play_music(self):
        if self.music_loaded and not self.is_muted:
            mixer.music.play(loops=-1)

    def pause_music(self):
        if self.music_loaded and mixer.get_init():
            mixer.music.pause()

    def unpause_music(self):
        if self.music_loaded and not self.is_muted and mixer.get_init():
            mixer.music.unpause()

    def stop_music(self):
        if self.music_loaded and mixer.get_init():
            mixer.music.stop()
