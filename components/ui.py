import math
import os
import sys
from functools import lru_cache

import pygame
from settings import *


CJK_FONT_NAMES = (
    'microsoftyahei', 'simhei', 'simsun', 'notosanscjksc', 'notosanscjk',
    'sourcehansanssc', 'sourcehansanscn', 'wenquanyimicrohei',
    'wenquanyizenhei', 'wqyzenhei', 'droidsansfallback',
    'arphicuming', 'arphicukai', 'arialunicode',
)

# 界面文案（按语言只显示其中一种；key 找不到时原样返回传入字符串）
TEXTS = {
    "zh": {
        "title": "中国象棋",
        "red_turn": "红方回合",
        "black_turn": "黑方回合",
        "check": "将军!",
        "panel": "对局面板",
        "rules": "规则",
        "win_rules": "胜负",
        "score": "比分",
        "begin": "游戏开始",
        "pause": "游戏暂停",
        "red_wins": "红方胜利",
        "black_wins": "黑方胜利",
        "captured": "吃子",
        "moves": "棋谱",
        "press_enter": "按回车或点击播放键开始",
        "general_captured": "擒将!",
        "checkmate": "将死!",
        "stalemate": "困毙!",
        "restart_hint": "按 R 重开",
        "robot_thinking": "机器人思考中…",
        "robot_on": "人机对弈·AI执",
        "pvp": "双人对弈",
        "red": "红",
        "black": "黑",
        "undo_left": "允许悔棋次数",
        "level_easy": "初级",
        "level_medium": "中级",
        "level_hard": "高级",
    },
    "en": {
        "title": "Chinese Chess",
        "red_turn": "RED TURN",
        "black_turn": "BLACK TURN",
        "check": "CHECK!",
        "panel": "PANEL",
        "rules": "Rules",
        "win_rules": "Win",
        "score": "Score",
        "begin": "GAME BEGIN",
        "pause": "GAME PAUSE",
        "red_wins": "RED WINS",
        "black_wins": "BLACK WINS",
        "captured": "Captured",
        "moves": "Moves",
        "press_enter": "Press Enter or Play to start",
        "general_captured": "General Captured",
        "checkmate": "Checkmate",
        "stalemate": "Stalemate",
        "restart_hint": "Press R to restart",
        "robot_thinking": "AI thinking...",
        "robot_on": "VS AI · AI plays",
        "pvp": "Two Players",
        "red": "RED",
        "black": "BLACK",
        "undo_left": "Undos left",
        "level_easy": "Easy",
        "level_medium": "Medium",
        "level_hard": "Hard",
    },
}


def _supports_chinese(path):
    try:
        metrics = pygame.font.Font(path, 20).metrics('中国象棋将帅')
    except (OSError, pygame.error):
        return False
    return all(metric is not None for metric in metrics)


# Windows 常见中文字体文件（直接按路径找，不依赖系统字体索引）
_WIN_FONT_FILES = (
    "msyh.ttc", "msyh.ttf", "msyhbd.ttc",          # 微软雅黑
    "simhei.ttf", "simsun.ttc", "simsunb.ttf",     # 黑体 / 宋体
    "simkai.ttf", "simfang.ttf", "Deng.ttf",       # 楷体 / 仿宋 / 等线
)


def _win_font_dir():
    return os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


@lru_cache(maxsize=1)
def _find_cjk_font():
    """找一个支持中文的字体文件路径。

    注意：pygame.font.get_fonts()/match_font() 依赖注册表枚举，
    某些系统注册表里有非字符串的脏数据会直接 TypeError 崩溃，
    所以先按已知文件路径找，系统索引只作为兜底并整体 try 住。
    """
    if sys.platform == "win32":
        font_dir = _win_font_dir()
        for filename in _WIN_FONT_FILES:
            path = os.path.join(font_dir, filename)
            if os.path.isfile(path) and _supports_chinese(path):
                return path

    try:
        installed_fonts = pygame.font.get_fonts()
    except Exception:
        installed_fonts = ()
    for name in CJK_FONT_NAMES + tuple(installed_fonts):
        try:
            path = pygame.font.match_font(name)
        except Exception:
            continue
        if path and _supports_chinese(path):
            return path

    if sys.platform == "win32":
        # 最后兜底：字体目录里任何支持中文的 ttf/ttc
        try:
            for filename in os.listdir(_win_font_dir()):
                if not filename.lower().endswith((".ttf", ".ttc")):
                    continue
                path = os.path.join(_win_font_dir(), filename)
                if _supports_chinese(path):
                    return path
        except OSError:
            pass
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
        self.perspective = RED_SIDE
        self.lang = DEFAULT_LANG

        # 三栏布局：左侧规则面板（与右边栏等宽对称）| 中间棋盘 | 右侧边栏
        self.left_panel_w = LEFT_PANEL_COL * BASE_BLOCK_SIZE
        self.play_area_w = block_size * PLAY_AREA_COL

        self.play_width = self.left_panel_w + self.play_area_w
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
        self.rules_piece_font = get_font(15, bold=True)

        self.compact_layout = False  # 双棋盘左视图（无左右面板）时为 True
        self.board_area_x = self.left_panel_w
        self.board_left = BOARD_LEFT
        self.board_cx = self.board_area_x + self.play_area_w // 2

        self.notes_pos = (self.board_cx, self.height // 2 - block_size * 2)
        self.header_pos = (self.play_width + block_size // 2, int(block_size * 0.8))
        self.instruct_pos = (self.play_width + block_size // 2, int(block_size * 2.1))
        # 操作说明行距收紧，面板整体上移，把空间留给棋谱
        # （行距 36->32，下方按钮/吃子/棋谱整体上移约一格）
        self.instruct_row_h = 32
        self.undo_visible = True  # 悔棋相关显示（计数/U键）仅人人对弈展示
        self.instruct_size = (self.sidebar_width - block_size,
                              len(INSTRUCTIONS) * self.instruct_row_h)

        btn_y = self.instruct_pos[1] + self.instruct_size[1]
        self.hint_btn_rect = pygame.Rect(
            width - int(block_size * 6), btn_y, block_size, block_size
        )
        self.lang_btn_rect = pygame.Rect(
            width - int(block_size * 4.5), btn_y, block_size, block_size
        )
        self.game_start_btn_rect = pygame.Rect(
            width - block_size * 3, btn_y, block_size, block_size
        )
        self.sound_btn_rect = pygame.Rect(
            width - block_size * 1.5, btn_y, block_size, block_size
        )

        self.history_area_pos = (self.play_width + block_size // 2,
                                 btn_y + block_size + 6)
        # 底部留出一条致谢链接的空间
        self.history_area_size = (self.sidebar_width - block_size,
                                  height - self.history_area_pos[1] - block_size)
        self.credit_rect = pygame.Rect(
            self.history_area_pos[0], height - block_size + 4,
            self.sidebar_width - block_size, block_size - 8)

        hx, hy = self.history_area_pos
        hw, hh = self.history_area_size
        # 棋谱列表区域在每帧 draw_history_area 里按吃子实际高度动态计算
        self.moves_list_rect = pygame.Rect(hx + 2, hy + 120, hw - 4, hh - 128)
        self.line_height = self.moves_font.get_height()
        self.max_visible_rounds = max(1, self.moves_list_rect.height // self.line_height)
        self.scrollbar_width = 8
        self.move_scroll = 0
        self.scrollbar_dragging = False
        self._drag_grab_offset = 0

    def set_board_layout(self, compact):
        """切换棋盘区域布局：compact=双棋盘左视图（无左右面板，画布从 0 开始）"""
        self.compact_layout = compact
        self.board_area_x = 0 if compact else self.left_panel_w
        self.board_left = (self.board_area_x
                           + (self.play_area_w - (BOARD_COLS - 1) * CELL_SIZE) // 2)
        self.board_cx = self.board_area_x + self.play_area_w // 2
        self.notes_pos = (self.board_cx, self.height // 2 - self.block_size * 2)

    def set_perspective(self, perspective):
        self.perspective = perspective

    # ---------- 语言 ----------
    def set_lang(self, lang):
        if lang in TEXTS:
            self.lang = lang

    def toggle_lang(self):
        """中英文界面切换"""
        self.lang = "en" if self.lang == "zh" else "zh"
        return self.lang

    def tr(self, key):
        """按当前语言取文案；key 不存在时原样返回（兼容直接传入的文本）"""
        return TEXTS.get(self.lang, {}).get(key, key)

    def board_to_pixel(self, col, row):
        if self.perspective == BLACK_SIDE:
            col = BOARD_COLS - 1 - col
            row = BOARD_ROWS - 1 - row
        return (self.board_left + col * CELL_SIZE, BOARD_TOP + row * CELL_SIZE)

    def pixel_to_board(self, pos):
        x, y = pos
        col = round((x - self.board_left) / CELL_SIZE)
        row = round((y - BOARD_TOP) / CELL_SIZE)
        if self.perspective == BLACK_SIDE:
            col = BOARD_COLS - 1 - col
            row = BOARD_ROWS - 1 - row
        if not (0 <= col < BOARD_COLS and 0 <= row < BOARD_ROWS):
            return None

        cx, cy = self.board_to_pixel(col, row)
        if math.hypot(x - cx, y - cy) <= PIECE_RADIUS + 6:
            return (col, row)
        return None

    def draw_game_area(self, screen):
        """绘制游戏区域与木质象棋棋盘"""
        screen.fill(BACKGROUND_COLOR,
                    rect=(self.board_area_x, 0, self.play_area_w, self.height))
        pygame.draw.rect(screen, BORDER_COLOR,
                         rect=(self.board_area_x, 0, self.play_area_w, self.height), width=1)

        title_font = self.title_font if self.lang == "zh" else self.notes_font
        title = title_font.render(self.tr("title"), True, SCORE_COLOR)
        screen.blit(title, title.get_rect(center=(self.board_cx, 36)))

        grid_w = (BOARD_COLS - 1) * CELL_SIZE
        grid_h = (BOARD_ROWS - 1) * CELL_SIZE
        frame_rect = pygame.Rect(
            self.board_left - FRAME_PADDING,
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
        if self.perspective == BLACK_SIDE:
            left_x = self.board_left + 6 * CELL_SIZE
            right_x = self.board_left + 2 * CELL_SIZE
        else:
            left_x = self.board_left + 2 * CELL_SIZE
            right_x = self.board_left + 6 * CELL_SIZE
        screen.blit(left_text, left_text.get_rect(center=(left_x, river_y)))
        screen.blit(right_text, right_text.get_rect(center=(right_x, river_y)))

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

    # 初级辅助·被威胁棋子标记色：亮蓝（与红/黑棋子、木色棋盘反差最大）
    THREAT_X_COLOR = (30, 95, 245)

    def _brush_stroke(self, screen, p1, p2, color, max_w=9):
        """毛笔风格笔画：沿线逐点铺圆，宽度按 sin 曲线两端尖、中间饱满"""
        x1, y1 = p1
        x2, y2 = p2
        steps = max(1, int(math.hypot(x2 - x1, y2 - y1) / 2))
        for i in range(steps + 1):
            t = i / steps
            w = max_w * (math.sin(math.pi * t) ** 0.6) + 0.4
            x = x1 + (x2 - x1) * t
            y = y1 + (y2 - y1) * t
            pygame.draw.circle(screen, color, (int(x), int(y)), max(1, int(w)))

    def draw_easy_hints(self, screen, danger_squares, threatened_pieces):
        """人机·初级辅助：危险落点（落子即死）画红 X，被攻击的己方棋子画蓝色毛笔大叉"""
        for col, row in danger_squares:
            cx, cy = self.board_to_pixel(col, row)
            s = 10
            pygame.draw.line(screen, CAPTURE_RING_COLOR,
                             (cx - s, cy - s), (cx + s, cy + s), 3)
            pygame.draw.line(screen, CAPTURE_RING_COLOR,
                             (cx - s, cy + s), (cx + s, cy - s), 3)
    def _brush_arc(self, screen, cx, cy, radius, color, max_w=9,
                   start_deg=-60, sweep_deg=320):
        """毛笔手写圈：沿圆弧铺点，两端尖中间粗，留缺口不闭合"""
        arc_len = 2 * math.pi * radius * sweep_deg / 360
        steps = max(1, int(arc_len / 2))
        for i in range(steps + 1):
            t = i / steps
            ang = math.radians(start_deg + sweep_deg * t)
            w = max_w * (math.sin(math.pi * t) ** 0.6) + 0.4
            x = cx + radius * math.cos(ang)
            y = cy + radius * math.sin(ang)
            pygame.draw.circle(screen, color, (int(x), int(y)), max(1, int(w)))

    def _draw_dashed_arrow(self, screen, p1, p2, color, width=2,
                           dash=8, gap=6, head=10):
        """细虚线箭头：p1 -> p2，末端带小三角箭头"""
        x1, y1 = p1
        x2, y2 = p2
        dist = math.hypot(x2 - x1, y2 - y1)
        if dist < 1:
            return
        ux, uy = (x2 - x1) / dist, (y2 - y1) / dist
        # 末端留出箭头位置
        line_end = dist - head
        t = 0.0
        while t < line_end:
            seg = min(dash, line_end - t)
            sx, sy = x1 + ux * t, y1 + uy * t
            ex, ey = x1 + ux * (t + seg), y1 + uy * (t + seg)
            pygame.draw.line(screen, color, (sx, sy), (ex, ey), width)
            t += dash + gap
        # 箭头（三角）
        tip = (x2, y2)
        left = (x2 - ux * head - uy * head * 0.55,
                y2 - uy * head + ux * head * 0.55)
        right = (x2 - ux * head + uy * head * 0.55,
                 y2 - uy * head - ux * head * 0.55)
        pygame.draw.polygon(screen, color, (tip, left, right))

    def draw_easy_hints(self, screen, danger_squares, threat_groups,
                        danger_color=None):
        """提示标记：危险落点（落子即死）画 X（红方红叉、黑方黑叉）；
        threat_groups 为 [(颜色, 被威胁棋子集合, 攻击箭头列表)]，按组着色"""
        x_color = danger_color if danger_color is not None else CAPTURE_RING_COLOR
        for col, row in danger_squares:
            cx, cy = self.board_to_pixel(col, row)
            s = 10
            pygame.draw.line(screen, x_color,
                             (cx - s, cy - s), (cx + s, cy + s), 3)
            pygame.draw.line(screen, x_color,
                             (cx - s, cy + s), (cx + s, cy - s), 3)
        for color, threatened_pieces, threat_arrows in threat_groups:
            for (fc, fr), (tc, tr) in threat_arrows:
                x1, y1 = self.board_to_pixel(fc, fr)
                x2, y2 = self.board_to_pixel(tc, tr)
                # 两端缩进棋子半径，避免箭头盖住棋子
                dist = math.hypot(x2 - x1, y2 - y1)
                if dist > PIECE_RADIUS * 2:
                    ux, uy = (x2 - x1) / dist, (y2 - y1) / dist
                    p1 = (x1 + ux * PIECE_RADIUS, y1 + uy * PIECE_RADIUS)
                    p2 = (x2 - ux * PIECE_RADIUS, y2 - uy * PIECE_RADIUS)
                    self._draw_dashed_arrow(screen, p1, p2, color)
            for col, row in threatened_pieces:
                cx, cy = self.board_to_pixel(col, row)
                # 毛笔手写圈（开口不闭合）
                self._brush_arc(screen, cx, cy, PIECE_RADIUS + 4, color)

    def draw_turn_indicator(self, screen, current_turn, in_check, undo_info=None):
        board_bottom = BOARD_TOP + (BOARD_ROWS - 1) * CELL_SIZE + FRAME_PADDING
        turn_label = self.tr("red_turn") if current_turn == RED_SIDE else self.tr("black_turn")
        if undo_info is not None:
            remaining, limit = undo_info
            turn_label += f" （{self.tr('undo_left')}：{remaining}/{limit}）"
        turn_color = RED if current_turn == RED_SIDE else WHITE
        text = self.bottom_font.render(turn_label, True, turn_color)
        screen.blit(text, text.get_rect(center=(self.board_cx, board_bottom + 20)))

        if in_check:
            warn = self.bottom_font.render(self.tr("check"), True, HIGHLIGHT_COLOR)
            screen.blit(warn, warn.get_rect(center=(self.board_cx, board_bottom + 50)))

    def draw_sidebar(self, screen):
        """绘制侧边栏"""
        pygame.draw.rect(screen, BORDER_COLOR,
                         rect=(self.play_width + 1, 0, self.sidebar_width, self.height),
                         width=1)

        header = self.status_font.render(self.tr("panel"), True, SCORE_COLOR)
        screen.blit(header, self.header_pos)

    def draw_instructions(self, screen, color):
        """绘制操作说明（只显示当前语言的一列说明，按键列右对齐）"""
        x, y = self.instruct_pos
        text_idx = 1 if self.lang == "zh" else 2
        key_idx = 0 if self.lang == "zh" else 1
        row_i = 0
        for entry in INSTRUCTIONS:
            key = entry[0]
            if isinstance(key, (tuple, list)):  # 鼠标动作的"按键"也是双语的
                key = key[key_idx]
            if key == "U" and not self.undo_visible:
                continue  # 人机对弈不显示悔棋按键
            desc = entry[text_idx]
            row_y = y + row_i * self.instruct_row_h
            row_i += 1
            desc_img = self.instruct_font.render(desc, True, color)
            key_img = self.instruct_font.render(key, True, color)
            screen.blit(desc_img, (x, row_y))
            screen.blit(key_img, (x + 220, row_y))

    # ---------- 左侧规则面板（纯图示，无文字描述） ----------

    def draw_rules_pane(self, screen):
        """左侧规则面板：2×4 迷你棋盘图示各棋子走法（兵分过河/未过河两格），
        底部独立区域图示胜负规则"""
        w = self.left_panel_w
        pygame.draw.rect(screen, BORDER_COLOR, rect=(0, 0, w, self.height), width=1)
        header = self.status_font.render(self.tr("rules"), True, SCORE_COLOR)
        screen.blit(header, (self.block_size // 2, self.header_pos[1]))

        top = self.instruct_pos[1]
        bottom = self.height - self.block_size // 2
        win_h = 128                      # 底部胜负规则区高度
        piece_bottom = bottom - win_h
        cols, rows = 2, 4
        cell_w = (w - 16) / cols
        cell_h = (piece_bottom - top) / rows
        order = [KING, ADVISOR, (SOLDIER, False), (SOLDIER, True),
                 ELEPHANT, HORSE, ROOK, CANNON]  # 兵：未过河 / 已过河
        for i, item in enumerate(order):
            c, r = i % cols, i // cols
            rect = pygame.Rect(int(8 + c * cell_w), int(top + r * cell_h),
                               int(cell_w), int(cell_h))
            if isinstance(item, tuple):
                self._draw_soldier_rule_cell(screen, rect, crossed=item[1])
            else:
                self._draw_piece_rule_cell(screen, rect, item)

        # 底部独立胜负规则区（带边框与小标题）
        box = pygame.Rect(8, int(piece_bottom + 10), w - 16, int(win_h - 14))
        pygame.draw.rect(screen, WOOD_DARK, box, width=1, border_radius=6)
        win_header = self.instruct_font.render(self.tr("win_rules"), True, SCORE_COLOR)
        screen.blit(win_header, win_header.get_rect(midtop=(box.centerx, box.top + 6)))
        self._draw_win_rules_cell(screen, box)

    def _mini_lattice(self, screen, rect, cols, rows, palace=False):
        """在矩形内绘制 cols×rows 路交叉点阵，返回取点函数 pt(col, row)"""
        pad = 12
        s = min((rect.width - 2 * pad) / max(1, cols - 1),
                (rect.height - 2 * pad) / max(1, rows - 1), 30)
        gw, gh = s * (cols - 1), s * (rows - 1)
        ox, oy = rect.centerx - gw / 2, rect.centery - gh / 2
        bg = pygame.Rect(0, 0, gw + 18, gh + 18)
        bg.center = (rect.centerx, rect.centery)
        pygame.draw.rect(screen, WOOD_LIGHT, bg, border_radius=4)
        pygame.draw.rect(screen, WOOD_DARK, bg, width=1, border_radius=4)
        for c in range(cols):
            pygame.draw.line(screen, WOOD_LINE,
                             (ox + c * s, oy), (ox + c * s, oy + gh), 1)
        for r in range(rows):
            pygame.draw.line(screen, WOOD_LINE,
                             (ox, oy + r * s), (ox + gw, oy + r * s), 1)
        if palace:  # 九宫斜线
            pygame.draw.line(screen, WOOD_LINE, (ox, oy), (ox + gw, oy + gh), 1)
            pygame.draw.line(screen, WOOD_LINE, (ox + gw, oy), (ox, oy + gh), 1)

        def pt(c, r):
            return (int(ox + c * s), int(oy + r * s))
        return pt, s

    def _mini_piece(self, screen, center, label, color, radius=13):
        """迷你棋子（与大棋子同款木纹样式）"""
        cx, cy = int(center[0]), int(center[1])
        pygame.draw.circle(screen, PIECE_SHADOW, (cx + 1, cy + 2), radius)
        pygame.draw.circle(screen, WOOD_LINE, (cx, cy), radius)
        pygame.draw.circle(screen, PIECE_EDGE, (cx, cy), radius - 1)
        pygame.draw.circle(screen, PIECE_FACE, (cx, cy), radius - 3)
        pygame.draw.circle(screen, color, (cx, cy), radius - 4, 1)
        img = self.rules_piece_font.render(label, True, color)
        screen.blit(img, img.get_rect(center=(cx, cy - 1)))

    def _mini_dot(self, screen, pos):
        """可走点（绿点，与棋盘上选子后的提示点一致）"""
        pygame.draw.circle(screen, LEGAL_DOT_COLOR, pos, 5)
        pygame.draw.circle(screen, WOOD_LINE, pos, 5, 1)

    def _mini_block(self, screen, pos):
        """障碍点（蹩马腿/塞象眼）：红色小方块"""
        r = pygame.Rect(0, 0, 9, 9)
        r.center = pos
        pygame.draw.rect(screen, CAPTURE_RING_COLOR, r, border_radius=2)

    def _mini_arrow(self, screen, p1, p2, color=LEGAL_DOT_COLOR):
        """方向箭头"""
        x1, y1 = p1
        x2, y2 = p2
        pygame.draw.line(screen, color, p1, p2, 2)
        ang = math.atan2(y2 - y1, x2 - x1)
        for da in (math.radians(150), math.radians(-150)):
            pygame.draw.line(screen, color, p2,
                             (x2 + 8 * math.cos(ang + da),
                              y2 + 8 * math.sin(ang + da)), 2)

    def _mini_cross(self, screen, center, size=9, color=CAPTURE_RING_COLOR):
        """红色叉号（被吃/禁止）"""
        cx, cy = int(center[0]), int(center[1])
        pygame.draw.line(screen, color, (cx - size, cy - size),
                         (cx + size, cy + size), 3)
        pygame.draw.line(screen, color, (cx - size, cy + size),
                         (cx + size, cy - size), 3)

    def _mini_check_badge(self, screen, center):
        """绿色对勾徽章（获胜方）"""
        cx, cy = int(center[0]), int(center[1])
        pygame.draw.circle(screen, PIECE_FACE, (cx, cy), 8)
        pygame.draw.circle(screen, LEGAL_DOT_COLOR, (cx, cy), 8, 1)
        pygame.draw.lines(screen, LEGAL_DOT_COLOR, False,
                          [(cx - 4, cy), (cx - 1, cy + 4), (cx + 5, cy - 4)], 2)

    def _draw_piece_rule_cell(self, screen, rect, ptype):
        """单个棋子的走法图示"""
        label = PIECE_LABELS[RED_SIDE][ptype]

        if ptype == KING:  # 帅：九宫内一步直走
            pt, _ = self._mini_lattice(screen, rect, 3, 3, palace=True)
            for c, r in ((0, 1), (2, 1), (1, 0), (1, 2)):
                self._mini_dot(screen, pt(c, r))
            self._mini_piece(screen, pt(1, 1), label, RED)

        elif ptype == ADVISOR:  # 仕：九宫内一步斜走
            pt, _ = self._mini_lattice(screen, rect, 3, 3, palace=True)
            for c, r in ((0, 0), (2, 0), (0, 2), (2, 2)):
                self._mini_dot(screen, pt(c, r))
            self._mini_piece(screen, pt(1, 1), label, RED)

        elif ptype == ELEPHANT:  # 相：田字斜走，红块=塞象眼
            pt, _ = self._mini_lattice(screen, rect, 5, 5)
            for c, r in ((0, 0), (4, 0), (0, 4), (4, 4)):
                self._mini_dot(screen, pt(c, r))
            for c, r in ((1, 1), (3, 1), (1, 3), (3, 3)):
                self._mini_block(screen, pt(c, r))
            self._mini_piece(screen, pt(2, 2), label, RED)

        elif ptype == HORSE:  # 马：日字走法，红块=蹩马腿
            pt, _ = self._mini_lattice(screen, rect, 5, 5)
            for c, r in ((1, 0), (3, 0), (0, 1), (4, 1),
                         (0, 3), (4, 3), (1, 4), (3, 4)):
                self._mini_dot(screen, pt(c, r))
            for c, r in ((2, 1), (2, 3), (1, 2), (3, 2)):
                self._mini_block(screen, pt(c, r))
            self._mini_piece(screen, pt(2, 2), label, RED)

        elif ptype == ROOK:  # 车：直线任意远
            pt, _ = self._mini_lattice(screen, rect, 5, 5)
            center = pt(2, 2)
            for target in (pt(2, 0), pt(2, 4), pt(0, 2), pt(4, 2)):
                self._mini_arrow(screen, center, target)
            self._mini_piece(screen, center, label, RED)

        elif ptype == CANNON:  # 炮：直行如车，隔一子吃子
            pt, _ = self._mini_lattice(screen, rect, 5, 5)
            origin = pt(1, 2)
            for c, r in ((1, 0), (1, 1), (1, 3), (1, 4)):
                self._mini_dot(screen, pt(c, r))
            screen_pos = pt(3, 2)  # 炮架
            pygame.draw.circle(screen, GRAY, screen_pos, 8)
            pygame.draw.circle(screen, WOOD_LINE, screen_pos, 8, 1)
            target = pt(4, 2)
            self._mini_arrow(screen, origin, target, color=CAPTURE_RING_COLOR)
            self._mini_piece(screen, target,
                             PIECE_LABELS[BLACK_SIDE][SOLDIER], BLACK)
            pygame.draw.circle(screen, CAPTURE_RING_COLOR, target, 16, 2)
            self._mini_piece(screen, origin, label, RED)

    def _draw_soldier_rule_cell(self, screen, rect, crossed):
        """兵的走法：crossed=已过河（可前可横）；否则未过河（仅向前一步）"""
        label = PIECE_LABELS[RED_SIDE][SOLDIER]
        pt, s = self._mini_lattice(screen, rect, 3, 3)
        left, right = pt(0, 0)[0] - 6, pt(2, 0)[0] + 6
        if crossed:
            # 河在身后（下方）：已过河，前进 + 左右横走
            river_y = (pt(0, 1)[1] + pt(0, 2)[1]) / 2
            dots, soldier = ((1, 0), (0, 1), (2, 1)), (1, 1)
        else:
            # 河在前方（上方）：未过河，只能向前一步
            river_y = (pt(0, 0)[1] + pt(0, 1)[1]) / 2
            dots, soldier = ((1, 1),), (1, 2)
        band = pygame.Rect(int(left), int(river_y - 4), int(right - left), 8)
        pygame.draw.rect(screen, (120, 170, 215), band, border_radius=3)
        pygame.draw.rect(screen, WOOD_LINE, band, width=1, border_radius=3)
        for c, r in dots:
            self._mini_dot(screen, pt(c, r))
        self._mini_piece(screen, pt(*soldier), label, RED)

    def _draw_win_rules_cell(self, screen, box):
        """胜负规则图示（独立区域内左右两幕）：左=擒将者胜；右=白脸将禁止"""
        yc = box.top + int(box.height * 0.62)
        # 左：帅擒将 → 帅胜（绿勾徽章）/ 将亡（红叉），竖直方向（将在上、帅在下）
        cx1 = box.centerx - 76
        self._mini_arrow(screen, (cx1, yc + 8), (cx1, yc - 8),
                         color=CAPTURE_RING_COLOR)
        self._mini_piece(screen, (cx1, yc - 24), PIECE_LABELS[BLACK_SIDE][KING], BLACK)
        self._mini_cross(screen, (cx1, yc - 24), size=15)
        self._mini_piece(screen, (cx1, yc + 24), PIECE_LABELS[RED_SIDE][KING], RED)
        self._mini_check_badge(screen, (cx1 + 14, yc + 24 - 14))
        # 右：两将同线照面（白脸将）→ 禁止（上下对峙，与棋盘方向一致）
        cx2 = box.centerx + 76
        self._mini_piece(screen, (cx2, yc - 24), PIECE_LABELS[BLACK_SIDE][KING], BLACK)
        self._mini_piece(screen, (cx2, yc + 24), PIECE_LABELS[RED_SIDE][KING], RED)
        y_dash = yc - 24 + 17
        while y_dash < yc + 24 - 17:
            pygame.draw.line(screen, GRAY, (cx2, y_dash), (cx2, y_dash + 5), 2)
            y_dash += 10
        self._mini_cross(screen, (cx2, yc), size=8)

    def draw_score(self, screen, red_score, black_score):
        """在棋盘下方绘制双方吃子得分"""
        text = self.bottom_font.render(
            f'{self.tr("score")}: {red_score} : {black_score}', True, SCORE_COLOR)
        board_bottom = BOARD_TOP + (BOARD_ROWS - 1) * CELL_SIZE + FRAME_PADDING
        screen.blit(text, text.get_rect(center=(self.board_cx, board_bottom + 84)))

    def draw_text(self, screen, text, subtext=None):
        """绘制游戏状态文本；text 是状态键（如 'GAME BEGIN'），subtext 是文案 key"""
        if text == 'GAME IS RUNNING':
            return

        state_keys = {
            'GAME BEGIN': 'begin',
            'GAME PAUSE': 'pause',
            'RED WINS': 'red_wins',
            'BLACK WINS': 'black_wins',
        }
        main_text = self.tr(state_keys.get(text, text))

        if subtext == "press_enter":
            sub_line = self.tr("press_enter")
        elif subtext:
            sub_line = f"{self.tr(subtext)} | {self.tr('restart_hint')}"
        else:
            sub_line = None

        box_h = 160 if sub_line else 124
        box_rect = pygame.Rect(0, 0, self.play_area_w - 60, box_h)
        box_rect.center = (self.notes_pos[0], self.notes_pos[1] + 26)

        backdrop = pygame.Surface((box_rect.width, box_rect.height), pygame.SRCALPHA)
        backdrop.fill((20, 20, 20, 225))
        screen.blit(backdrop, box_rect.topleft)
        pygame.draw.rect(screen, SCORE_COLOR, box_rect, width=1, border_radius=4)

        rendered = self.notes_font.render(main_text, True, NOTES_COLOR)
        top_y = box_rect.top + 14
        if sub_line:
            screen.blit(rendered, rendered.get_rect(midtop=(box_rect.centerx, top_y + 10)))
        else:
            screen.blit(rendered, rendered.get_rect(midtop=(box_rect.centerx, top_y + 24)))

        if sub_line:
            sub = self.text_font.render(sub_line, True, WHITE)
            screen.blit(sub, sub.get_rect(midtop=(box_rect.centerx, top_y + 94)))

    def _captured_group_height(self, pieces, max_width):
        """吃子组实际占用的高度（0~2 行），与 _draw_captured_group 的布局一致"""
        count = len(pieces)
        if count == 0:
            return 0
        radius, step, row_step = 13, 30, 28
        per_row = max(1, (max_width - radius * 2) // step + 1)
        if count > per_row * 2:
            radius, row_step = 10, 24
            per_row = max(1, (max_width - radius * 2) // (radius * 2 + 4) + 1)
        rows = min(2, (count + per_row - 1) // per_row)
        return rows * row_step

    def draw_history_area(self, screen, history, captured_by_red, captured_by_black,
                          status_line=None):
        """绘制吃子与棋谱记录区域；吃子区按实际占用压缩，空间留给棋谱。

        status_line：棋谱区顶部常驻的对弈模式/机器人等级提示（亮金色）
        """
        x, y = self.history_area_pos
        w, h = self.history_area_size
        pygame.draw.rect(screen, SCORE_COLOR, (x, y, w, h), width=1)

        pad = 10
        label = self.text_font.render(self.tr("captured"), True, SCORE_COLOR)
        screen.blit(label, (x + pad, y + 6))

        # 两组吃子紧凑排布：没吃子不占高度
        gy = y + 34
        red_h = self._captured_group_height(captured_by_red, w - 2 * pad)
        black_h = self._captured_group_height(captured_by_black, w - 2 * pad)
        if red_h:
            self._draw_captured_group(screen, captured_by_red, x + pad, gy, w - 2 * pad)
            gy += red_h + 4
        if black_h:
            self._draw_captured_group(screen, captured_by_black, x + pad, gy, w - 2 * pad)
            gy += black_h + 4

        divider_y = max(gy + 2, y + 38)
        pygame.draw.line(screen, SCORE_COLOR, (x + 1, divider_y), (x + w - 1, divider_y), 1)

        moves_label = self.text_font.render(self.tr("moves"), True, SCORE_COLOR)
        screen.blit(moves_label, (x + pad, divider_y + 4))

        # 对弈模式/机器人等级提示放在「棋谱」标签右侧同一行，
        # 不独占一行，棋谱区能多显示最近几条记录
        if status_line:
            status_img = self.subtitle_font.render(status_line, True, HIGHLIGHT_COLOR)
            sx = x + pad + moves_label.get_width() + 12
            if sx + status_img.get_width() <= x + w - pad:
                screen.blit(status_img, (sx, divider_y + 8))
            else:  # 空间不够才换行
                screen.blit(status_img, (x + pad, divider_y + 28))

        # 棋谱列表区域：从标题下方一直到面板底部，每帧按实际高度更新
        list_top = divider_y + 32
        self.moves_list_rect = pygame.Rect(
            x + 2, list_top, w - 4, max(0, y + h - list_top - 8))
        self.max_visible_rounds = max(1, self.moves_list_rect.height // self.line_height)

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
            red_text = ("◆" if red_record.by_robot else "") + red_record.notation
            red_img = self.moves_font.render(red_text, True, RED)
            screen.blit(red_img, (x + pad + num_w, cy))
            if black_record is not None:
                black_text = ("◆" if black_record.by_robot else "") + black_record.notation
                black_img = self.moves_font.render(black_text, True, WHITE)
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

    # Pixabay 音效致谢（点击跳转到对应站点）
    CREDIT_URLS = {
        "zh": "https://pixabay.com/zh/sound-effects",
        "en": "https://pixabay.com/service/about/",
    }

    def credit_url(self):
        return self.CREDIT_URLS.get(self.lang, self.CREDIT_URLS["en"])

    def draw_credit(self, screen):
        """面板最下方：Pixabay 音效致谢链接（可点击）"""
        text = ("音效支持: pixabay.com/zh/sound-effects" if self.lang == "zh"
                else "SFX by: pixabay.com/service/about/")
        color = (110, 165, 230)
        img = get_font(13).render(text, True, color)
        rect = img.get_rect(midleft=(self.credit_rect.x + 2,
                                     self.credit_rect.centery))
        screen.blit(img, rect)
        pygame.draw.line(screen, color,
                         (rect.left, rect.bottom + 1), (rect.right, rect.bottom + 1), 1)

    def draw_hint_button(self, screen, hints_on):
        """初级提示开关按钮（棋子样式"示"字；开=亮蓝，关=灰）"""
        rect = self.hint_btn_rect
        cx, cy = rect.center
        radius = rect.width // 2 - 2
        color = self.THREAT_X_COLOR if hints_on else GRAY
        pygame.draw.circle(screen, PIECE_SHADOW, (cx + 1, cy + 2), radius)
        pygame.draw.circle(screen, PIECE_EDGE, (cx, cy), radius)
        pygame.draw.circle(screen, PIECE_FACE, (cx, cy), radius - 2)
        pygame.draw.circle(screen, color, (cx, cy), radius - 5, 2)
        img = get_font(24, bold=True).render("示", True, color)
        screen.blit(img, img.get_rect(center=(cx, cy - 1)))

    def draw_lang_button(self, screen):
        """绘制中/英文切换按钮：做成一枚象棋棋子，显示当前语言，点击切换"""
        rect = self.lang_btn_rect
        cx, cy = rect.center
        radius = rect.width // 2 - 2

        # 棋子风格：阴影 + 木边 + 木面，与棋盘上的棋子一致
        pygame.draw.circle(screen, PIECE_SHADOW, (cx + 1, cy + 2), radius)
        pygame.draw.circle(screen, PIECE_EDGE, (cx, cy), radius)
        pygame.draw.circle(screen, PIECE_FACE, (cx, cy), radius - 2)
        pygame.draw.circle(screen, PIECE_EDGE, (cx, cy), radius - 5, 1)

        if self.lang == "zh":
            glyph = "中"
            font = get_font(24, bold=True)
        else:
            glyph = "EN"
            font = get_font(15, bold=True)
        text = font.render(glyph, True, DARK_RED)
        screen.blit(text, text.get_rect(center=(cx, cy - 1)))
