import os
import pygame
from pygame import image
from settings import *

RES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "res")


class ResourceManager:
    def __init__(self, block_size):
        self.block_size = block_size
        self.sound_on_img = None
        self.sound_off_img = None
        self.game_start_img = None
        self.game_pause_img = None

        self.load_images()

    def load_images(self):
        """加载按钮图片资源"""
        try:
            self.sound_on_img = image.load(os.path.join(RES_DIR, "sound_on.jpg"))
            self.sound_off_img = image.load(os.path.join(RES_DIR, "sound_off.jpg"))
            self.game_start_img = image.load(os.path.join(RES_DIR, "play.jpg"))
            self.game_pause_img = image.load(os.path.join(RES_DIR, "pause.jpg"))
            self.scale_buttons()
        except Exception as exc:
            print(f"按钮图片加载失败，使用备用图标: {exc}")
            self.create_fallback_resources()

    def scale_buttons(self):
        """缩放按钮图片"""
        btn_size = (self.block_size, self.block_size)
        self.sound_on_img = pygame.transform.scale(self.sound_on_img, btn_size)
        self.sound_off_img = pygame.transform.scale(self.sound_off_img, btn_size)
        self.game_start_img = pygame.transform.scale(self.game_start_img, btn_size)
        self.game_pause_img = pygame.transform.scale(self.game_pause_img, btn_size)

    def create_fallback_resources(self):
        """创建备用按钮图标"""
        self.sound_on_img = self.create_sound_button(False)
        self.sound_off_img = self.create_sound_button(True)
        self.game_start_img = self.create_game_button(False)
        self.game_pause_img = self.create_game_button(True)

    def create_sound_button(self, muted):
        """创建声音按钮"""
        button = pygame.Surface((self.block_size, self.block_size))
        button.fill((80, 80, 80))

        pygame.draw.polygon(button, WHITE, [
            (self.block_size * 0.25, self.block_size * 0.5),
            (self.block_size * 0.75, self.block_size * 0.25),
            (self.block_size * 0.75, self.block_size * 0.75)
        ])
        pygame.draw.circle(button, WHITE, (self.block_size * 0.5, self.block_size * 0.5),
                           self.block_size * 0.3, 2)

        if muted:
            pygame.draw.line(button, RED,
                             (self.block_size * 0.25, self.block_size * 0.25),
                             (self.block_size * 0.75, self.block_size * 0.75), 3)

        return button

    def create_game_button(self, is_pause):
        """创建游戏控制按钮"""
        button = pygame.Surface((self.block_size, self.block_size))
        button.fill((80, 80, 80))

        if is_pause:
            pygame.draw.rect(button, WHITE,
                             (self.block_size * 0.3, self.block_size * 0.2,
                              self.block_size * 0.15, self.block_size * 0.6))
            pygame.draw.rect(button, WHITE,
                             (self.block_size * 0.55, self.block_size * 0.2,
                              self.block_size * 0.15, self.block_size * 0.6))
        else:
            pygame.draw.polygon(button, WHITE, [
                (self.block_size * 0.3, self.block_size * 0.2),
                (self.block_size * 0.3, self.block_size * 0.8),
                (self.block_size * 0.8, self.block_size * 0.5)
            ])

        return button
