import ctypes
import os
import sys
import pygame
from pygame import mixer

from settings import *
from decorator import print_function_name
from components.board import Board
from components.ui import UI
from components.resources import ResourceManager
from components.audio import AudioManager


def enable_dpi_awareness():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except (AttributeError, OSError):
                pass


def get_work_area_size():
    if sys.platform == "win32":
        try:
            class RECT(ctypes.Structure):
                _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                            ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

            rect = RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                return rect.right - rect.left, rect.bottom - rect.top
        except (AttributeError, OSError):
            pass
    info = pygame.display.Info()
    return info.current_w, info.current_h


class ChineseChessGame:
    @print_function_name
    def __init__(self):
        enable_dpi_awareness()
        os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
        pygame.init()
        try:
            mixer.init()
        except Exception as exc:
            print(f"音频初始化失败: {exc}")

        self.init_display()

        self.board = Board()
        self.ui = UI(CANVAS_WIDTH, CANVAS_HEIGHT, BASE_BLOCK_SIZE)
        self.resources = ResourceManager(BASE_BLOCK_SIZE)
        self.audio = AudioManager()

        self.running = True
        self.current_turn = RED_SIDE
        self.selected_piece = None
        self.legal_moves = []
        self.text = "GAME BEGIN"
        self.is_paused = True
        self.game_over = False
        self.winner = None
        self.end_reason = ""

    def init_display(self):
        """初始化显示设置，根据可用屏幕区域调整初始窗口大小"""
        work_w, work_h = get_work_area_size()
        scale = min(
            1.0,
            (work_w - 40) / CANVAS_WIDTH,
            (work_h - 80) / CANVAS_HEIGHT,
        )
        win_w = max(MIN_WINDOW_WIDTH, int(CANVAS_WIDTH * scale))
        win_h = max(MIN_WINDOW_HEIGHT, int(CANVAS_HEIGHT * scale))

        self.screen = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
        caption = "Chinese Chess" if os.environ.get("WSL_DISTRO_NAME") else "中国象棋 (Chinese Chess)"
        pygame.display.set_caption(caption)
        self.canvas = pygame.Surface((CANVAS_WIDTH, CANVAS_HEIGHT)).convert()
        self._update_viewport()
        self.clock = pygame.time.Clock()

    def _update_viewport(self):
        win_w, win_h = self.screen.get_size()
        if win_w / CANVAS_WIDTH <= win_h / CANVAS_HEIGHT:
            view_w = win_w
            view_h = max(1, round(win_w * CANVAS_HEIGHT / CANVAS_WIDTH))
        else:
            view_h = win_h
            view_w = max(1, round(win_h * CANVAS_WIDTH / CANVAS_HEIGHT))

        self.viewport = pygame.Rect(
            (win_w - view_w) // 2, (win_h - view_h) // 2, view_w, view_h
        )
        self.scaled_canvas = pygame.Surface((view_w, view_h)).convert()

    def _window_to_canvas(self, pos):
        if not self.viewport.collidepoint(pos):
            return None
        x = (pos[0] - self.viewport.x) * CANVAS_WIDTH / self.viewport.width
        y = (pos[1] - self.viewport.y) * CANVAS_HEIGHT / self.viewport.height
        return (x, y)

    @print_function_name
    def new_game(self):
        """开始新游戏"""
        self.board.reset()
        self.ui.reset_move_scroll()
        self.current_turn = RED_SIDE
        self.selected_piece = None
        self.legal_moves = []
        self.text = "GAME BEGIN"
        self.is_paused = True
        self.game_over = False
        self.winner = None
        self.end_reason = ""
        self.audio.stop_music()
        self.update_display()

    def handle_events(self):
        """处理游戏事件"""
        for event in pygame.event.get():
            if event.type == pygame.QUIT or \
               (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                self.running = False
                return

            if event.type == pygame.VIDEORESIZE:
                self.handle_resize(event.w, event.h)

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                canvas_pos = self._window_to_canvas(event.pos)
                if canvas_pos is not None:
                    if self.ui.handle_scrollbar_press(canvas_pos, len(self.board.history)):
                        continue
                    self.handle_mouse_click(canvas_pos)

            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self.ui.stop_scrollbar_drag()

            if event.type == pygame.MOUSEMOTION and self.ui.scrollbar_dragging:
                canvas_pos = self._window_to_canvas(event.pos)
                if canvas_pos is not None:
                    self.ui.drag_scrollbar_to(canvas_pos[1], len(self.board.history))

            if event.type == pygame.MOUSEWHEEL:
                wheel_pos = getattr(event, "pos", pygame.mouse.get_pos())
                canvas_pos = self._window_to_canvas(wheel_pos)
                if canvas_pos is not None and self.ui.is_over_moves(canvas_pos):
                    self.ui.scroll_moves(event.y, len(self.board.history))

            if event.type == pygame.KEYDOWN:
                self.handle_key_press(event.key)

    def handle_resize(self, width, height):
        """处理窗口大小变化"""
        if width <= 0 or height <= 0:
            return
        width = max(MIN_WINDOW_WIDTH, width)
        height = max(MIN_WINDOW_HEIGHT, height)
        self.screen = pygame.display.set_mode((width, height), pygame.RESIZABLE)
        self._update_viewport()

    def handle_mouse_click(self, pos):
        """处理鼠标点击"""
        if self.ui.sound_btn_rect.collidepoint(pos):
            self.audio.toggle_mute()
            return

        if self.ui.game_start_btn_rect.collidepoint(pos):
            self.toggle_pause()
            return

        if self.is_paused or self.game_over:
            return

        board_pos = self.ui.pixel_to_board(pos)
        if board_pos is None:
            return

        if self.selected_piece is not None and board_pos in self.legal_moves:
            self.execute_move(self.selected_piece, board_pos)
            return

        clicked_piece = self.board.get_piece(*board_pos)
        if clicked_piece is not None and clicked_piece.color == self.current_turn:
            self.selected_piece = clicked_piece
            self.legal_moves = self.board.get_legal_moves(clicked_piece)
        else:
            self.selected_piece = None
            self.legal_moves = []

    def handle_key_press(self, key):
        """处理键盘按键"""
        if key == pygame.K_m:
            self.audio.toggle_mute()
            return

        if self.game_over:
            if key in (pygame.K_r, pygame.K_RETURN):
                self.new_game()
                self.is_paused = False
                self.text = 'GAME IS RUNNING'
                self.audio.play_start()
                self.audio.play_music()
            elif key == pygame.K_u:
                self.undo_move()
            return

        if key == pygame.K_RETURN:
            self.toggle_pause()
        elif key == pygame.K_r:
            self.new_game()
            self.is_paused = False
            self.text = 'GAME IS RUNNING'
            self.audio.play_start()
            self.audio.play_music()
        elif key == pygame.K_u and not self.is_paused:
            self.undo_move()

    def toggle_pause(self):
        """切换暂停状态"""
        if self.game_over:
            return

        self.is_paused = not self.is_paused

        if self.is_paused:
            self.audio.play_pause()
            self.audio.pause_music()
            self.text = 'GAME PAUSE'
        else:
            self.audio.play_start()
            if self.text == 'GAME BEGIN':
                self.audio.play_music()
            else:
                self.audio.unpause_music()
            self.text = 'GAME IS RUNNING'

    def execute_move(self, piece, to_pos):
        """执行走子并检查胜负"""
        record = self.board.make_move(piece, to_pos[0], to_pos[1])
        if record is None:
            return False

        if record.captured is not None:
            self.audio.play_capture()
        else:
            self.audio.play_move()

        self.selected_piece = None
        self.legal_moves = []
        self.ui.reset_move_scroll()

        enemy = self.board.opponent(self.current_turn)
        if record.captured is not None and record.captured.piece_type == KING:
            self.end_game(self.current_turn, "擒将! General Captured")
        elif not self.board.has_legal_moves(enemy):
            reason = "将死! Checkmate" if self.board.is_in_check(enemy) else "困毙! Stalemate"
            self.end_game(self.current_turn, reason)
        else:
            self.current_turn = enemy

        return True

    def end_game(self, winner, reason):
        """结束对局"""
        self.game_over = True
        self.winner = winner
        self.end_reason = reason
        self.is_paused = True
        self.text = "RED WINS" if winner == RED_SIDE else "BLACK WINS"
        self.audio.pause_music()
        self.audio.play_lose()

    def undo_move(self):
        """悔棋"""
        if not self.board.history:
            return

        self.board.undo()
        self.ui.reset_move_scroll()
        self.current_turn = self.board.opponent(self.current_turn)
        self.selected_piece = None
        self.legal_moves = []

        if self.game_over:
            self.game_over = False
            self.winner = None
            self.end_reason = ""
            self.is_paused = False
            self.text = 'GAME IS RUNNING'

        self.audio.play_pause()

    def update_display(self):
        """更新游戏显示"""
        self.canvas.fill(EMPTY_FILLED_COLOR)

        self.ui.draw_game_area(self.canvas)
        self.ui.draw_sidebar(self.canvas)

        last_move = self.board.history[-1] if self.board.history else None
        self.ui.draw_last_move(self.canvas, last_move)

        for piece in self.board.all_pieces():
            center = self.ui.board_to_pixel(*piece.pos)
            piece.draw(self.canvas, center, self.ui.piece_font,
                       selected=(piece is self.selected_piece))

        self.ui.draw_legal_moves(self.canvas, self.board, self.legal_moves)
        self.ui.draw_turn_indicator(
            self.canvas, self.current_turn,
            self.board.is_in_check(self.current_turn) and not self.game_over
        )

        self.ui.draw_instructions(self.canvas, SCORE_COLOR)
        self.ui.draw_score(
            self.canvas,
            self.board.material_score(RED_SIDE),
            self.board.material_score(BLACK_SIDE),
        )
        self.ui.draw_history_area(
            self.canvas, self.board.history,
            self.board.captured_by(RED_SIDE),
            self.board.captured_by(self.board.opponent(RED_SIDE)),
        )

        if self.game_over:
            self.ui.draw_text(self.canvas, self.text,
                              f"{self.end_reason} | 按 R 重开 R: Restart")
        else:
            subtext = "按回车或点击播放键开始  Press Enter or Play" if self.text == 'GAME BEGIN' else None
            self.ui.draw_text(self.canvas, self.text, subtext)

        self.ui.draw_buttons(
            self.canvas, self.audio.is_muted, self.is_paused,
            self.resources.sound_on_img, self.resources.sound_off_img,
            self.resources.game_start_img, self.resources.game_pause_img
        )

        pygame.transform.smoothscale(
            self.canvas, (self.viewport.width, self.viewport.height), self.scaled_canvas
        )
        self.screen.fill(BLACK)
        self.screen.blit(self.scaled_canvas, self.viewport.topleft)
        pygame.display.update()

    def run(self):
        """运行游戏主循环"""
        self.new_game()

        while self.running:
            self.handle_events()
            self.update_display()
            self.clock.tick(60)

        self.audio.stop_music()
        pygame.quit()


if __name__ == "__main__":
    game = ChineseChessGame()
    game.run()
