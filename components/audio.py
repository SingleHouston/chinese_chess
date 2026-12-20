import os
from pygame import mixer

RES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "res")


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

        self.load_audio()

    def load_audio(self):
        """加载音频资源"""
        if not mixer.get_init():
            print("音频设备未初始化")
            return

        sound_files = {
            'sound_start': "ReadyGo.WAV",
            'sound_pause': "Pause.wav",
            'sound_move': "DelLines.wav",
            'sound_capture': "Pass.wav",
            'sound_lose_game': "lost.wav",
            'sound_game_over': "GAMEOVER.WAV",
        }
        for attr, filename in sound_files.items():
            path = os.path.join(RES_DIR, filename)
            try:
                setattr(self, attr, mixer.Sound(file=path))
            except Exception as exc:
                print(f"音效加载失败({path}): {exc}")

        try:
            mixer.music.load(os.path.join(
                RES_DIR, "ChineseChess_Guzheng_BGM.wav"))
            self.music_loaded = True
        except Exception as exc:
            print(f"背景音乐加载失败: {exc}")

        self.set_volume(1.0)

    def set_volume(self, volume):
        """设置音量"""
        self.is_muted = volume == 0.0

        for sound in (self.sound_start, self.sound_pause, self.sound_move,
                      self.sound_capture, self.sound_lose_game, self.sound_game_over):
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
        if self.sound_move:
            self.sound_move.play()

    def play_capture(self):
        if self.sound_capture:
            self.sound_capture.play()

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
