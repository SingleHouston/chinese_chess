# 中国象棋：反复棋禁令 + 悔棋上限 + 警告音 单元测试（开发自测用）
import pygame
pygame.init()
from components.board import Board
from components.piece import Piece
from settings import *


def empty_board():
    b = Board()
    b.grid = [[None] * BOARD_COLS for _ in range(BOARD_ROWS)]
    b.history = []
    b.grid[9][3] = Piece(KING, RED_SIDE, 3, 9)
    b.grid[0][5] = Piece(KING, BLACK_SIDE, 5, 0)
    return b


# ---------- 反复棋禁令（A->B->A->B 之后才禁 B->A） ----------
b = empty_board()
b.grid[9][0] = Piece(ROOK, RED_SIDE, 0, 9)
b.grid[0][1] = Piece(HORSE, BLACK_SIDE, 1, 0)

b.make_move(b.grid[9][0], 0, 8)              # 1 红车 A->B
b.make_move(b.grid[0][1], 2, 2)              # 黑马
b.make_move(b.grid[8][0], 0, 9)              # 2 红车 B->A（允许）
b.make_move(b.grid[2][2], 3, 4)              # 黑马
# 两步往返时 A->B 仍允许
moves = b.get_legal_moves(b.grid[9][0])
assert (0, 8) in moves, "两步往返后 A->B 应仍然允许"
assert b._shuttle_forbidden(RED_SIDE) == set()

b.make_move(b.grid[9][0], 0, 8)              # 3 红车 A->B（形成 A->B->A->B）
b.make_move(b.grid[4][3], 1, 3)              # 黑马
# 现在禁止 B->A
moves = b.get_legal_moves(b.grid[8][0])
assert (0, 9) not in moves, "A->B->A->B 之后应禁止 B->A"
assert (0, 7) in moves, "其它方向应允许"
assert not b.is_legal_move(b.grid[8][0], 0, 9), "is_legal_move 也应拦截"
# 黑方不受影响
moves_b = b.get_legal_moves(b.grid[3][1])
assert moves_b, "黑方走子不受红方反复棋影响"
# 被动方豁免：棋子正被追击（逃窜）不适用禁令
b4 = empty_board()
b4.grid[9][0] = Piece(ROOK, RED_SIDE, 0, 9)
b4.grid[5][0] = Piece(ROOK, BLACK_SIDE, 0, 5)   # 黑车沿 0 列攻击 (0,8)
b4.grid[0][1] = Piece(HORSE, BLACK_SIDE, 1, 0)
b4.make_move(b4.grid[9][0], 0, 8)                # 红车 A->B
b4.make_move(b4.grid[0][1], 2, 2)                # 黑马
b4.make_move(b4.grid[8][0], 0, 9)                # 红车 B->A
b4.make_move(b4.grid[2][2], 3, 4)                # 黑马
b4.make_move(b4.grid[9][0], 0, 8)                # 红车 A->B（形成反复）
b4.make_move(b4.grid[4][3], 1, 3)                # 黑马
# 车在 (0,8) 正被黑车追击 -> 被动方 -> 禁令不适用
assert b4._shuttle_forbidden(RED_SIDE) == set(), "被追击的被动方不应被禁"
moves = b4.get_legal_moves(b4.grid[8][0])
assert (0, 9) in moves, "被动方逃子应允许 B->A"
print("passive exemption OK")

# 死局豁免：王在九宫内被己方棋子堵住所有出口，仅剩往返一步
b5 = empty_board()  # 红王 (3,9)，黑王 (5,0)
b5.grid[9][4] = Piece(SOLDIER, RED_SIDE, 4, 9)   # 堵 (4,9)
b5.grid[8][2] = Piece(SOLDIER, RED_SIDE, 2, 8)   # 堵 (2,8)
b5.grid[8][4] = Piece(SOLDIER, RED_SIDE, 4, 8)   # 堵 (4,8)
b5.grid[7][3] = Piece(SOLDIER, RED_SIDE, 3, 7)   # 堵 (3,7)
b5.grid[0][1] = Piece(HORSE, BLACK_SIDE, 1, 0)
b5.make_move(b5.grid[9][3], 3, 8)                # 红王 A->B
b5.make_move(b5.grid[0][1], 2, 2)                # 黑马
b5.make_move(b5.grid[8][3], 3, 9)                # 红王 B->A
b5.make_move(b5.grid[2][2], 3, 4)                # 黑马
b5.make_move(b5.grid[9][3], 3, 8)                # 红王 A->B（形成反复）
b5.make_move(b5.grid[4][3], 1, 3)                # 黑马
# 王只剩 (3,8)->(3,9) 可走 -> 死局 -> 禁令不适用
assert b5._shuttle_forbidden(RED_SIDE) == set(), "死局不应被禁"
moves = b5.get_legal_moves(b5.grid[8][3])
assert (3, 9) in moves, "死局时应允许唯一的 B->A"
print("deadlock exemption OK")

print("shuttle rule OK")

# ---------- 悔棋上限 + 人机屏蔽 ----------
from game import ChineseChessGame


class _AudioStub:
    def __init__(self):
        self.warnings = 0

    def play_warning(self):
        self.warnings += 1

    def __getattr__(self, name):
        return lambda *a, **k: None


def cell(c, r, game=None):  # 红方视角像素坐标（跟随 UI 布局，含左侧规则面板偏移）
    gg = game or g
    gg.ui.set_perspective(RED_SIDE)
    return gg.ui.board_to_pixel(c, r)


def cell_black(c, r, game=None):  # 黑方视角镜像
    gg = game or g
    gg.ui.set_perspective(BLACK_SIDE)
    return gg.ui.board_to_pixel(c, r)


# 人人对弈：限 2 次，第 3 次警告
g = ChineseChessGame()
g.robot_side = None
g.is_paused = False
g.text = "GAME IS RUNNING"
stub = _AudioStub()
g.audio = stub


def mv(c1, c2, black=False, game=None):
    gg = game or g
    persp = BLACK_SIDE if black else RED_SIDE
    gg.handle_mouse_click(c1, persp)
    gg.handle_mouse_click(c2, persp)


mv(cell(4, 6), cell(4, 5))                    # 红兵 (4,6)->(4,5)
mv(cell_black(4, 3), cell_black(4, 4), True)  # 黑卒 (4,3)->(4,4)
mv(cell(4, 5), cell(4, 4))                    # 红兵 (4,5)->(4,4)
assert len(g.board.history) == 3, f"history={len(g.board.history)}"
g.undo_move()
assert len(g.board.history) == 2 and g.undo_used == 1
g.undo_move()
assert len(g.board.history) == 1 and g.undo_used == 2
w0 = stub.warnings
g.undo_move()
assert len(g.board.history) == 1 and g.undo_used == 2, "第 3 次悔棋应被拒绝"
assert stub.warnings == w0 + 1, "悔棋超限应响警告"
print("undo limit + warning OK")

# 人机对弈：悔棋不生效、U 键隐藏、计数隐藏
g2 = ChineseChessGame()
g2.robot_side = BLACK_SIDE  # 显式设为人机模式（启动模式随屏幕数变化）
assert g2.robot_side is not None
g2._undo_visible = False
g2.is_paused = False
g2.text = "GAME IS RUNNING"
g2.handle_mouse_click(cell(4, 6), RED_SIDE)
g2.handle_mouse_click(cell(4, 5), RED_SIDE)
h0 = len(g2.board.history)
g2.undo_move()
assert len(g2.board.history) == h0, "人机模式悔棋应不生效"
print("AI-mode undo blocked OK")

# 反复棋点击 -> 警告音且不走子（人人对弈）
g3 = ChineseChessGame()
g3.robot_side = None
g3.is_paused = False
g3.text = "GAME IS RUNNING"
stub3 = _AudioStub()
g3.audio = stub3
b3 = empty_board()
b3.grid[9][0] = Piece(ROOK, RED_SIDE, 0, 9)
b3.grid[0][1] = Piece(HORSE, BLACK_SIDE, 1, 0)
g3.board = b3
mv(cell(0, 9), cell(0, 8), game=g3)                    # 红车 A->B
mv(cell_black(1, 0), cell_black(2, 2), True, game=g3)  # 黑马
mv(cell(0, 8), cell(0, 9), game=g3)                    # 红车 B->A
mv(cell_black(2, 2), cell_black(3, 4), True, game=g3)  # 黑马
mv(cell(0, 9), cell(0, 8), game=g3)                    # 红车 A->B（形成反复）
mv(cell_black(3, 4), cell_black(1, 3), True, game=g3)  # 黑马
# 红车选中后试图 B->A -> 警告
g3.handle_mouse_click(cell(0, 8), RED_SIDE)
h_before = len(g3.board.history)
g3.handle_mouse_click(cell(0, 9), RED_SIDE)
assert stub3.warnings == 1, f"反复棋应响 1 次警告, 实际 {stub3.warnings}"
assert len(g3.board.history) == h_before, "被禁的反复棋不应走子"
assert g3.selected_piece is not None, "警告后应保持选中"
print("shuttle warning OK")

g._teardown_windows()
g2._teardown_windows()
g3._teardown_windows()
pygame.quit()
print("ALL CHESS TESTS PASS")
