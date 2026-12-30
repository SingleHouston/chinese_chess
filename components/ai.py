"""中国象棋 AI：Alpha-Beta 剪枝 + MVV-LVA 吃子排序 + 超时保护"""
import time

from settings import *

MATE_SCORE = 100000
INF = MATE_SCORE * 10

# 各棋子的位置加成（从红方视角的 10x9 表；黑方翻转复用）
# 兵：过河后越深入越高分
_SOLDIER_BONUS = (
    (0, 0, 0, 0, 0, 0, 0, 0, 0),
    (0, 0, 0, 0, 0, 0, 0, 0, 0),
    (0, 0, 0, 0, 0, 0, 0, 0, 0),
    (0, 0, 0, 0, 0, 0, 0, 0, 0),
    (10, 0, 10, 0, 20, 0, 10, 0, 10),
    (20, 10, 30, 30, 40, 30, 30, 10, 20),
    (30, 30, 40, 50, 60, 50, 40, 30, 30),
    (40, 50, 60, 70, 80, 70, 60, 50, 40),
    (50, 60, 70, 80, 90, 80, 70, 60, 50),
    (0, 0, 0, 0, 0, 0, 0, 0, 0),
)

class ChessAI:
    def __init__(self, depth=3, time_limit=1.0):
        self.depth = depth
        self.time_limit = time_limit
        self._deadline = 0.0
        self.nodes = 0

    # ---------- 对外接口 ----------
    def choose_move(self, board, color):
        """返回 (piece, (col, row))；无棋可走返回 None"""
        moves = self._ordered_moves(board, color)
        if not moves:
            return None
        self._deadline = time.monotonic() + self.time_limit
        self.nodes = 0
        best = None
        best_score = -INF
        alpha = -INF
        for piece, to in moves:
            if board.make_move(piece, *to) is None:
                continue
            score = -self._search(board, self.depth - 1, -INF, -alpha,
                                  board.opponent(color), 1)
            board.undo()
            if score > best_score:
                best_score, best = score, (piece, to)
            alpha = max(alpha, best_score)
            if self._timed_out():
                break
        return best

    # ---------- 搜索 ----------
    def _timed_out(self):
        return time.monotonic() > self._deadline

    def _search(self, board, depth, alpha, beta, color, ply):
        self.nodes += 1
        if self.nodes % 512 == 0 and self._timed_out():
            return 0
        if board.find_king(color) is None:
            return -MATE_SCORE + ply
        if depth == 0:
            return self._evaluate(board, color)

        moves = self._ordered_moves(board, color)
        if not moves:
            # 被将死或困毙都算输；ply 小者优先（更快取胜）
            return -MATE_SCORE + ply

        best = -INF
        for piece, to in moves:
            if board.make_move(piece, *to) is None:
                continue
            score = -self._search(board, depth - 1, -beta, -alpha,
                                  board.opponent(color), ply + 1)
            board.undo()
            if score > best:
                best = score
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best

    # ---------- 走法生成与排序 ----------
    def _ordered_moves(self, board, color):
        """生成某方全部合法走法，吃子（MVV-LVA）排前面加速剪枝"""
        moves = []
        for piece in board.all_pieces(color):
            for to in board.get_legal_moves(piece):
                moves.append((piece, to))
        moves.sort(key=lambda m: self._move_order_score(board, m), reverse=True)
        return moves

    @staticmethod
    def _move_order_score(board, move):
        piece, (col, row) = move
        target = board.get_piece(col, row)
        score = 0
        if target is not None:
            score = target.value * 10 - piece.value
        return score

    # ---------- 评估 ----------
    def _evaluate(self, board, color):
        score = 0
        for piece in board.all_pieces():
            value = piece.value + self._positional(piece)
            if piece.color == color:
                score += value
            else:
                score -= value
        return score

    @staticmethod
    def _positional(piece):
        if piece.piece_type == SOLDIER:
            # 红方直接用表，黑方上下翻转
            row = piece.row if piece.color == RED_SIDE else BOARD_ROWS - 1 - piece.row
            return _SOLDIER_BONUS[row][piece.col]
        if piece.piece_type in (ROOK, CANNON, HORSE):
            # 占据中间两条线的小奖励
            if piece.col == 4:
                return 10
            if piece.col in (3, 5):
                return 5
        return 0
