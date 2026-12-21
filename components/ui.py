import math
from functools import lru_cache

import pygame
from settings import *


CJK_FONT_NAMES = (
    'microsoftyahei', 'simhei', 'simsun', 'notosanscjksc', 'notosanscjk',
    'sourcehansanssc', 'sourcehansanscn', 'wenquanyimicrohei',
    'wenquanyizenhei', 'wqyzenhei', 'droidsansfallback',
    'arphicuming', 'arphicukai', 'arialunicode',
)


def _supports_chinese(path):
    try:
        metrics = pygame.font.Font(path, 20).metrics('中国象棋将帅')
    except (OSError, pygame.error):
        return False
    return all(metric is not None for metric in metrics)


@lru_cache(maxsize=1)
def _find_cjk_font():
    installed_fonts = pygame.font.get_fonts()
    for name in CJK_FONT_NAMES + tuple(installed_fonts):
        path = pygame.font.match_font(name)
        if path and _supports_chinese(path):
            return path
    return None


def get_font(size, bold=False):
    path = _find_cjk_font()
    if path:
        font = pygame.font.Font(path, size)
        font.set_bold(bold)
        return font
    return pygame.font.SysFont(None, size, bold=bold)


class UI:
    def __init__(self, width, height, block_size):
        self.width = width
        self.height = height
        self.block_size = block_size

        self.play_width = block_size * PLAY_AREA_COL
        self.sidebar_width = block_size * SIDEBAR_COL

        self.title_font = get_font(44, bold=True)
        self.subtitle_font = get_font(16)
        self.river_font = get_font(30, bold=True)
        self.piece_font = get_font(30, bold=True)
        self.small_piece_font = get_font(14, bold=True)
        self.tiny_piece_font = get_font(12, bold=True)
        self.notes_font = get_font(46, bold=True)
        self.subnote_font = get_font(22)
        self.text_font = get_font(22)
        self.moves_font = get_font(20)
        self.status_font = get_font(24, bold=True)
        self.bottom_font = get_font(22, bold=True)
        self.instruct_font = get_font(20)

        self.notes_pos = (self.play_width // 2, self.height // 2 - block_size * 2)
        self.header_pos = (self.play_width + block_size // 2, block_size)
        self.instruct_pos = (self.play_width + block_size // 2, int(block_size * 2.5))
        self.instruct_size = (self.sidebar_width - block_size,
                              len(INSTRUCTIONS) * block_size)

        btn_y = self.instruct_pos[1] + self.instruct_size[1]
        self.game_start_btn_rect = pygame.Rect(
            width - block_size * 3, btn_y, block_size, block_size
        )
        self.sound_btn_rect = pygame.Rect(
            width - block_size * 1.5, btn_y, block_size, block_size
        )

        self.history_area_pos = (self.play_width + block_size // 2,
                                 btn_y + block_size + 16)
        self.history_area_size = (self.sidebar_width - block_size,
                                  height - self.history_area_pos[1] - block_size // 2)

        hx, hy = self.history_area_pos
        hw, hh = self.history_area_size
        self.moves_list_rect = pygame.Rect(hx + 2, hy + 196, hw - 4, hh - 204)
        self.line_height = self.moves_font.get_height()
        self.max_visible_rounds = max(1, self.moves_list_rect.height // self.line_height)
        self.scrollbar_width = 8
        self.move_scroll = 0
        self.scrollbar_dragging = False
        self._drag_grab_offset = 0

    @staticmethod
    def board_to_pixel(col, row):
        return (BOARD_LEFT + col * CELL_SIZE, BOARD_TOP + row * CELL_SIZE)

    @staticmethod
    def pixel_to_board(pos):
        x, y = pos
        col = round((x - BOARD_LEFT) / CELL_SIZE)
        row = round((y - BOARD_TOP) / CELL_SIZE)
        if not (0 <= col < BOARD_COLS and 0 <= row < BOARD_ROWS):
            return None

        cx, cy = UI.board_to_pixel(col, row)
        if math.hypot(x - cx, y - cy) <= PIECE_RADIUS + 6:
            return (col, row)
        return None

    def draw_game_area(self, screen):
        """绘制游戏区域与木质象棋棋盘"""
        screen.fill(BACKGROUND_COLOR, rect=(0, 0, self.play_width, self.height))
        pygame.draw.rect(screen, BORDER_COLOR,
                         rect=(0, 0, self.play_width, self.height), width=1)

        title = self.title_font.render("中国象棋", True, SCORE_COLOR)
        screen.blit(title, title.get_rect(center=(self.play_width // 2, 36)))
        subtitle = self.subtitle_font.render("CHINESE CHESS", True, GRAY)
        screen.blit(subtitle, subtitle.get_rect(center=(self.play_width // 2, 72)))

        grid_w = (BOARD_COLS - 1) * CELL_SIZE
        grid_h = (BOARD_ROWS - 1) * CELL_SIZE
        frame_rect = pygame.Rect(
            BOARD_LEFT - FRAME_PADDING,
            BOARD_TOP - FRAME_PADDING,
            grid_w + FRAME_PADDING * 2,
            grid_h + FRAME_PADDING * 2,
        )
        pygame.draw.rect(screen, WOOD_FRAME, frame_rect, border_radius=6)

        inner_rect = frame_rect.inflate(-12, -12)
        pygame.draw.rect(screen, WOOD_LIGHT, inner_rect, border_radius=3)
        pygame.draw.rect(screen, WOOD_DARK, inner_rect, width=2, border_radius=3)

        for i in range(14):
            gy = inner_rect.top + 12 + i * 40
            if gy < inner_rect.bottom - 6:
                shade = (226, 183, 118) if i % 2 == 0 else (238, 197, 132)
                pygame.draw.line(screen, shade,
                                 (inner_rect.left + 6, gy),
                                 (inner_rect.right - 6, gy + 6), 1)

        self._draw_grid_lines(screen)
        self._draw_river_and_palaces(screen)
        self._draw_position_markers(screen)

    def _draw_grid_lines(self, screen):
        for row in range(BOARD_ROWS):
            start = self.board_to_pixel(0, row)
            end = self.board_to_pixel(BOARD_COLS - 1, row)
            pygame.draw.line(screen, WOOD_LINE, start, end, 2)

        for col in range(BOARD_COLS):
            top = self.board_to_pixel(col, 0)
            bottom = self.board_to_pixel(col, BOARD_ROWS - 1)
            if col in (0, BOARD_COLS - 1):
                pygame.draw.line(screen, WOOD_LINE, top, bottom, 2)
            else:
                river_top = self.board_to_pixel(col, 4)
                river_bottom = self.board_to_pixel(col, 5)
                pygame.draw.line(screen, WOOD_LINE, top, river_top, 2)
                pygame.draw.line(screen, WOOD_LINE, river_bottom, bottom, 2)

    def _draw_river_and_palaces(self, screen):
        for color, r0, r1 in ((BLACK_SIDE, 0, 2), (RED_SIDE, 7, 9)):
            pygame.draw.line(screen, WOOD_LINE,
                             self.board_to_pixel(3, r0), self.board_to_pixel(5, r1), 2)
            pygame.draw.line(screen, WOOD_LINE,
                             self.board_to_pixel(5, r0), self.board_to_pixel(3, r1), 2)

        river_y = (BOARD_TOP + 4 * CELL_SIZE + BOARD_TOP + 5 * CELL_SIZE) // 2
        left_text = self.river_font.render("楚  河", True, WOOD_LINE)
        right_text = self.river_font.render("漢  界", True, WOOD_LINE)
        screen.blit(left_text, left_text.get_rect(center=(BOARD_LEFT + 2 * CELL_SIZE, river_y)))
        screen.blit(right_text, right_text.get_rect(center=(BOARD_LEFT + 6 * CELL_SIZE, river_y)))

    def _draw_position_markers(self, screen):
        points = [
            (1, 2), (7, 2), (1, 7), (7, 7),
            (0, 3), (2, 3), (4, 3), (6, 3), (8, 3),
            (0, 6), (2, 6), (4, 6), (6, 6), (8, 6),
        ]
        gap = 5
        length = 9
        for col, row in points:
            cx, cy = self.board_to_pixel(col, row)
            for sx in (-1, 1):
                if (col == 0 and sx == -1) or (col == BOARD_COLS - 1 and sx == 1):
                    continue
                for sy in (-1, 1):
                    ox = cx + sx * gap
                    oy = cy + sy * gap
                    pygame.draw.line(screen, WOOD_LINE, (ox, oy), (ox + sx * length, oy), 2)
                    pygame.draw.line(screen, WOOD_LINE, (ox, oy), (ox, oy + sy * length), 2)

    def draw_last_move(self, screen, last_move):
        if last_move is None:
            return
        for pos in (last_move.from_pos, last_move.to_pos):
            cx, cy = self.board_to_pixel(*pos)
            r = PIECE_RADIUS + 4
            pygame.draw.circle(screen, HIGHLIGHT_COLOR, (cx, cy), r, 2)

    def draw_legal_moves(self, screen, board, legal_moves):
        for col, row in legal_moves:
            cx, cy = self.board_to_pixel(col, row)
            if board.get_piece(col, row) is None:
                pygame.draw.circle(screen, LEGAL_DOT_COLOR, (cx, cy), 7)
                pygame.draw.circle(screen, WOOD_LINE, (cx, cy), 7, 1)
            else:
                pygame.draw.circle(screen, CAPTURE_RING_COLOR, (cx, cy), PIECE_RADIUS + 3, 3)

    def draw_turn_indicator(self, screen, current_turn, in_check):
        board_bottom = BOARD_TOP + (BOARD_ROWS - 1) * CELL_SIZE + FRAME_PADDING
        turn_label = "红方回合  RED TURN" if current_turn == RED_SIDE else "黑方回合  BLACK TURN"
        turn_color = RED if current_turn == RED_SIDE else WHITE
        text = self.bottom_font.render(turn_label, True, turn_color)
        screen.blit(text, text.get_rect(center=(self.play_width // 2, board_bottom + 20)))

        if in_check:
            warn = self.bottom_font.render("将军! CHECK!", True, HIGHLIGHT_COLOR)
            screen.blit(warn, warn.get_rect(center=(self.play_width // 2, board_bottom + 50)))

    def draw_sidebar(self, screen):
        """绘制侧边栏"""
        pygame.draw.rect(screen, BORDER_COLOR,
                         rect=(self.play_width + 1, 0, self.sidebar_width, self.height),
                         width=1)

        header = self.status_font.render("对局面板  PANEL", True, SCORE_COLOR)
        screen.blit(header, self.header_pos)

    def draw_instructions(self, screen, color):
        """绘制操作说明(中文 / 英文 / 按键 三列对齐)"""
        x, y = self.instruct_pos
        for i, (key, zh_text, en_text) in enumerate(INSTRUCTIONS):
            row_y = y + i * self.block_size
            zh_img = self.instruct_font.render(zh_text, True, color)
            en_img = self.instruct_font.render(en_text, True, color)
            key_img = self.instruct_font.render(key, True, color)
            screen.blit(zh_img, (x, row_y))
            screen.blit(en_img, (x + 96, row_y))
            screen.blit(key_img, (x + 220, row_y))

    def draw_score(self, screen, red_score, black_score):
        """在棋盘下方绘制双方吃子得分"""
        text = self.bottom_font.render(f'比分 Score: {red_score} : {black_score}', True, SCORE_COLOR)
        board_bottom = BOARD_TOP + (BOARD_ROWS - 1) * CELL_SIZE + FRAME_PADDING
        screen.blit(text, text.get_rect(center=(self.play_width // 2, board_bottom + 84)))

    def draw_text(self, screen, text, subtext=None):
        """绘制游戏状态文本"""
        if text == 'GAME IS RUNNING':
            return

        state_labels = {
            'GAME BEGIN': ('游戏开始', 'GAME BEGIN'),
            'GAME PAUSE': ('游戏暂停', 'GAME PAUSE'),
            'RED WINS': ('红方胜利', 'RED WINS'),
            'BLACK WINS': ('黑方胜利', 'BLACK WINS'),
        }
        zh_text, en_text = state_labels.get(text, (text, ''))

        box_h = 160 if subtext else 124
        box_rect = pygame.Rect(0, 0, self.play_width - 60, box_h)
        box_rect.center = (self.notes_pos[0], self.notes_pos[1] + 26)

        backdrop = pygame.Surface((box_rect.width, box_rect.height), pygame.SRCALPHA)
        backdrop.fill((20, 20, 20, 225))
        screen.blit(backdrop, box_rect.topleft)
        pygame.draw.rect(screen, SCORE_COLOR, box_rect, width=1, border_radius=4)

        rendered = self.notes_font.render(zh_text, True, NOTES_COLOR)
        top_y = box_rect.top + 14
        screen.blit(rendered, rendered.get_rect(midtop=(box_rect.centerx, top_y)))

        if en_text:
            en_rendered = self.subnote_font.render(en_text, True, SCORE_COLOR)
            screen.blit(en_rendered, en_rendered.get_rect(
                midtop=(box_rect.centerx, top_y + 56)))

        if subtext:
            sub = self.text_font.render(subtext, True, WHITE)
            screen.blit(sub, sub.get_rect(midtop=(box_rect.centerx, top_y + 94)))

    def draw_history_area(self, screen, history, captured_by_red, captured_by_black):
        """绘制吃子与棋谱记录区域"""
        x, y = self.history_area_pos
        w, h = self.history_area_size
        pygame.draw.rect(screen, SCORE_COLOR, (x, y, w, h), width=1)

        pad = 10
        label = self.text_font.render("吃子 Captured", True, SCORE_COLOR)
        screen.blit(label, (x + pad, y + 6))

        self._draw_captured_group(screen, captured_by_red, x + pad, y + 36, w - 2 * pad)
        self._draw_captured_group(screen, captured_by_black, x + pad, y + 96, w - 2 * pad)

        divider_y = y + 158
        pygame.draw.line(screen, SCORE_COLOR, (x + 1, divider_y), (x + w - 1, divider_y), 1)

        moves_label = self.text_font.render("棋谱 Moves", True, SCORE_COLOR)
        screen.blit(moves_label, (x + pad, divider_y + 4))

        max_scroll = self.max_move_scroll(len(history))
        self.move_scroll = max(0, min(self.move_scroll, max_scroll))

        rounds = []
        for i in range(0, len(history), 2):
            red_record = history[i]
            black_record = history[i + 1] if i + 1 < len(history) else None
            rounds.append((i // 2 + 1, red_record, black_record))

        end_idx = len(rounds) - self.move_scroll
        start_idx = max(0, end_idx - self.max_visible_rounds)
        visible_rounds = rounds[start_idx:end_idx]

        list_rect = self.moves_list_rect
        num_w = self.moves_font.size("000. ")[0]
        col_w = self.moves_font.size("炮二平五")[0] + 16

        screen.set_clip(list_rect)
        for row_offset, (move_no, red_record, black_record) in enumerate(visible_rounds):
            cy = list_rect.y + row_offset * self.line_height
            num_img = self.moves_font.render(f"{move_no}.", True, SCORE_COLOR)
            screen.blit(num_img, (x + pad, cy))
            red_img = self.moves_font.render(red_record.notation, True, RED)
            screen.blit(red_img, (x + pad + num_w, cy))
            if black_record is not None:
                black_img = self.moves_font.render(black_record.notation, True, WHITE)
                screen.blit(black_img, (x + pad + num_w + col_w, cy))
        screen.set_clip(None)

        thumb = self.scrollbar_thumb_rect(len(history))
        if thumb is not None:
            track = self.scrollbar_track_rect()
            pygame.draw.rect(screen, (68, 68, 68), track, border_radius=4)
            thumb_color = HIGHLIGHT_COLOR if self.scrollbar_dragging else (196, 168, 62)
            pygame.draw.rect(screen, thumb_color, thumb, border_radius=4)

    def reset_move_scroll(self):
        self.move_scroll = 0
        self.scrollbar_dragging = False

    def max_move_scroll(self, history_len):
        total_rounds = (history_len + 1) // 2
        return max(0, total_rounds - self.max_visible_rounds)

    def scrollbar_track_rect(self):
        r = self.moves_list_rect
        return pygame.Rect(r.right - self.scrollbar_width - 2, r.top,
                           self.scrollbar_width, r.height)

    def scrollbar_thumb_rect(self, history_len):
        max_scroll = self.max_move_scroll(history_len)
        if max_scroll <= 0:
            return None
        track = self.scrollbar_track_rect()
        total_rounds = (history_len + 1) // 2
        thumb_h = max(24, int(track.height * self.max_visible_rounds / total_rounds))
        travel = track.height - thumb_h
        offset = round(travel * (max_scroll - self.move_scroll) / max_scroll)
        return pygame.Rect(track.x, track.y + offset, track.width, thumb_h)

    def is_over_moves(self, pos):
        return self.moves_list_rect.collidepoint(pos)

    def scroll_moves(self, steps, history_len):
        max_scroll = self.max_move_scroll(history_len)
        self.move_scroll = max(0, min(max_scroll, self.move_scroll + steps))

    def handle_scrollbar_press(self, pos, history_len):
        thumb = self.scrollbar_thumb_rect(history_len)
        if thumb is None:
            return False
        if thumb.inflate(8, 4).collidepoint(pos):
            self.scrollbar_dragging = True
            if thumb.collidepoint(pos):
                self._drag_grab_offset = pos[1] - thumb.y
            else:
                self._drag_grab_offset = thumb.height // 2
                self.drag_scrollbar_to(pos[1], history_len)
            return True
        return False

    def drag_scrollbar_to(self, mouse_y, history_len):
        if not self.scrollbar_dragging:
            return
        max_scroll = self.max_move_scroll(history_len)
        if max_scroll <= 0:
            return
        track = self.scrollbar_track_rect()
        thumb = self.scrollbar_thumb_rect(history_len)
        travel = track.height - thumb.height
        if travel <= 0:
            return
        top = max(track.y, min(track.bottom - thumb.height, mouse_y - self._drag_grab_offset))
        ratio = (top - track.y) / travel
        self.move_scroll = max(0, min(max_scroll, round(max_scroll * (1.0 - ratio))))

    def stop_scrollbar_drag(self):
        self.scrollbar_dragging = False

    def _draw_captured_group(self, screen, pieces, x, y, max_width):
        count = len(pieces)
        if count == 0:
            return

        radius = 13
        step = radius * 2 + 4
        row_step = radius * 2 + 2
        font = self.small_piece_font
        per_row = max(1, (max_width - radius * 2) // step + 1)

        if count > per_row * 2:
            radius = 10
            font = self.tiny_piece_font
            row_step = radius * 2 + 4
            per_row = max(1, (max_width - radius * 2) // (radius * 2 + 4) + 1)
            step = min(radius * 2 + 4, (max_width - radius * 2) / max(1, per_row - 1))

        for i, piece in enumerate(pieces):
            row, col = divmod(i, per_row)
            if row >= 2:
                break
            cx = round(x + radius + col * step)
            cy = y + row * row_step + radius
            pygame.draw.circle(screen, PIECE_EDGE, (cx, cy), radius)
            pygame.draw.circle(screen, PIECE_FACE, (cx, cy), radius - 2)
            glyph = font.render(piece.label, True, piece.ui_color)
            screen.blit(glyph, glyph.get_rect(center=(cx, cy - 1)))

    def draw_buttons(self, screen, is_muted, is_paused,
                     sound_on_img, sound_off_img,
                     game_start_img, game_pause_img):
        """绘制控制按钮"""
        sound_img = sound_off_img if is_muted else sound_on_img
        screen.blit(sound_img, self.sound_btn_rect)

        game_img = game_start_img if is_paused else game_pause_img
        screen.blit(game_img, self.game_start_btn_rect)
