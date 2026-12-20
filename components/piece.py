import pygame
from settings import *


class Piece:
    def __init__(self, piece_type, color, col, row):
        self.piece_type = piece_type
        self.color = color
        self.col = col
        self.row = row

    @property
    def pos(self):
        return (self.col, self.row)

    @pos.setter
    def pos(self, value):
        self.col, self.row = value

    @property
    def label(self):
        return PIECE_LABELS[self.color][self.piece_type]

    @property
    def value(self):
        return PIECE_VALUES[self.piece_type]

    @property
    def ui_color(self):
        return RED if self.color == RED_SIDE else BLACK

    def draw(self, screen, center, font, selected=False):
        cx, cy = int(center[0]), int(center[1])
        radius = PIECE_RADIUS

        pygame.draw.circle(screen, PIECE_SHADOW, (cx + 2, cy + 3), radius)
        pygame.draw.circle(screen, WOOD_LINE, (cx, cy), radius)
        pygame.draw.circle(screen, PIECE_EDGE, (cx, cy), radius - 1)
        pygame.draw.circle(screen, PIECE_FACE, (cx, cy), radius - 3)

        ring_color = HIGHLIGHT_COLOR if selected else self.ui_color
        ring_width = 3 if selected else 2
        pygame.draw.circle(screen, ring_color, (cx, cy), radius - 5, ring_width)

        text = font.render(self.label, True, self.ui_color)
        text_rect = text.get_rect(center=(cx, cy - 1))
        screen.blit(text, text_rect)
