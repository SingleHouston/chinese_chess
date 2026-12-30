"""中国象棋 AI：Alpha-Beta 剪枝 + 三档难度

- easy   初级：只看 1 层（眼前得失），带随机性，适合新手
- medium 中级：看 3 层，材料 + 基础位置评估
- hard   高级：看 4 层，评估加入布局意识（子力出动/中路控制/机动性）
           和进攻意识（威胁对方棋子、压制将门、将军奖励）
"""
import random
import time

from settings import *

MATE_SCORE = 100000
INF = MATE_SCORE * 10

LEVELS = {
    "easy":   {"depth": 1, "time": 0.4, "jitter": 60,  "rich_eval": False},
    "medium": {"depth": 3, "time": 1.0, "jitter": 0,   "rich_eval": False},
    "hard":   {"depth": 4, "time": 2.0, "jitter": 0,   "rich_eval": True},
}

# 兵的推进奖励表（红方视角；黑方翻转复用）：过河后越深入越高分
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

# 马的位置奖励（红方视角）：中心活跃、卧槽/挂角位高分
_HORSE_BONUS = (
    (0, 5, 10, 10, 10, 10, 10, 5, 0),
    (5, 10, 15, 20, 20, 20, 15, 10, 5),
    (5, 15, 25, 30, 35, 30, 25, 15, 5),
    (5, 15, 25, 35, 40, 35, 25, 15, 5),
    (0, 10, 20, 30, 35, 30, 20, 10, 0),
    (0, 5, 15, 25, 30, 25, 15, 5, 0),
    (0, 5, 10, 20, 25, 20, 10, 5, 0),
    (0, 5, 10, 15, 20, 15, 10, 5, 0),
    (0, 0, 5, 10, 15, 10, 5, 0, 0),
    (0, 0, 0, 5, 10, 5, 0, 0, 0),
)


class _SearchTimeout(Exception):
    """搜索超时：立即中断整棵搜索树，保留目前已找到的最好走法"""


class ChessAI:
    def __init__(self, level="medium"):
        self.nodes = 0
        self._deadline = 0.0
        self._rng = random.Random()
        self.set_level(level)

    def set_level(self, level):
        cfg = LEVELS.get(level, LEVELS["medium"])
        self.level = level if level in LEVELS else "medium"
        self.depth = cfg["depth"]
        self.time_limit = cfg["time"]
        self.jitter = cfg["jitter"]
        self.rich_eval = cfg["rich_eval"]

    # ---------- 对外接口 ----------
    def choose_move(self, board, color):
        """返回 (from_pos, to_pos)；无棋可走返回 None。超时保留当前最好结果"""
        moves = self._ordered_moves(board, color)
        if not moves:
            return None
        self._deadline = time.monotonic() + self.time_limit
        self.nodes = 0
        best = None
        best_score = -INF
        alpha = -INF
        # 同分时随机挑一个（初级尤其需要，避免每局一模一样）
        try:
            for piece, to in moves:
                frm = piece.pos
                state = self._fast_make(board, piece, to)
                try:
                    if board.is_in_check(color):  # 走完被将军 -> 非法
                        continue
                    score = -self._search(board, self.depth - 1, -INF, -alpha,
                                          board.opponent(color), 1)
                finally:
                    self._fast_undo(board, state)  # 超时异常也要还原棋盘
                if self.jitter:
                    score += self._rng.uniform(-self.jitter, self.jitter)
                # 注意：score 可能恰好等于 -INF（唯一活棋走向必败），
                # 用 best is None 兜底，保证任何合法走法都能被选中
                if best is None or score > best_score:
                    best_score, best = score, (frm, to)
                alpha = max(alpha, best_score)
                if self._timed_out():
                    break
        except _SearchTimeout:
            pass
        return best

    # ---------- 快速走子/撤销（不生成记谱、不进历史，大幅提速）----------
    @staticmethod
    def _fast_make(board, piece, to):
        state = (piece, piece.pos, board.grid[to[1]][to[0]])
        board.grid[piece.row][piece.col] = None
        board.grid[to[1]][to[0]] = piece
        piece.col, piece.row = to
        return state

    @staticmethod
    def _fast_undo(board, state):
        piece, frm, captured = state
        board.grid[piece.row][piece.col] = captured
        piece.col, piece.row = frm
        board.grid[frm[1]][frm[0]] = piece

    # ---------- 搜索 ----------
    def _timed_out(self):
        return time.monotonic() > self._deadline

    def _search(self, board, depth, alpha, beta, color, ply):
        self.nodes += 1
        if self.nodes % 128 == 0 and self._timed_out():
            raise _SearchTimeout()  # 立即中止整棵树，不再遍历剩余分支
        if board.find_king(color) is None:
            return -MATE_SCORE + ply
        if depth == 0:
            return self._evaluate(board, color)

        moves = self._ordered_moves(board, color)
        if not moves:
            # 被将死或困毙都算输；ply 小者优先（更快取胜）
            return -MATE_SCORE + ply

        enemy = board.opponent(color)
        best = -INF
        for piece, to in moves:
            state = self._fast_make(board, piece, to)
            try:
                if board.is_in_check(color):  # 送将，非法
                    continue
                score = -self._search(board, depth - 1, -beta, -alpha, enemy, ply + 1)
            finally:
                self._fast_undo(board, state)  # 超时异常也要还原棋盘
            if score > best:
                best = score
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best

    # ---------- 走法生成与排序 ----------
    def _ordered_moves(self, board, color):
        """生成某方全部走法（伪合法，合法性在展开时校验），吃子 MVV-LVA 优先"""
        moves = []
        for piece in board.all_pieces(color):
            for to in board.get_pseudo_legal_moves(piece):
                moves.append((piece, to))
        moves.sort(key=lambda m: self._move_order_score(board, m), reverse=True)
        return moves

    @staticmethod
    def _move_order_score(board, move):
        piece, (col, row) = move
        target = board.grid[row][col]
        if target is not None:
            return target.value * 10 - piece.value
        return 0

    # ---------- 评估 ----------
    def _evaluate(self, board, color):
        score = 0
        for piece in board.all_pieces():
            value = piece.value + self._positional(piece)
            if piece.color == color:
                score += value
            else:
                score -= value
        if self.rich_eval:
            score += self._rich_eval(board, color)
        return score

    @staticmethod
    def _positional(piece):
        if piece.piece_type == SOLDIER:
            row = piece.row if piece.color == RED_SIDE else BOARD_ROWS - 1 - piece.row
            return _SOLDIER_BONUS[row][piece.col]
        if piece.piece_type == HORSE:
            row = piece.row if piece.color == RED_SIDE else BOARD_ROWS - 1 - piece.row
            return _HORSE_BONUS[row][piece.col]
        if piece.piece_type in (ROOK, CANNON):
            if piece.col == 4:
                return 10
            if piece.col in (3, 5):
                return 5
        return 0

    def _rich_eval(self, board, color):
        """高级评估：布局意识 + 进攻意识"""
        enemy = board.opponent(color)
        score = 0

        # 机动性：可走步数越多越好
        my_moves = 0
        enemy_moves = 0
        my_threat = 0      # 我威胁（可吃）的对方子力总价值
        enemy_threat = 0   # 对方威胁我的子力总价值
        enemy_king = board.find_king(enemy)
        enemy_king_zone = set()
        if enemy_king is not None:
            for dc in (-1, 0, 1):
                for dr in (-1, 0, 1):
                    enemy_king_zone.add((enemy_king.col + dc, enemy_king.row + dr))

        for piece in board.all_pieces():
            pseudo = board.get_pseudo_legal_moves(piece)
            mine = piece.color == color
            if mine:
                my_moves += len(pseudo)
            else:
                enemy_moves += len(pseudo)

            # 布局意识：车马炮离开初始位置（出动子力）
            if piece.piece_type in (HORSE, CANNON, ROOK):
                home_row = 9 if piece.color == RED_SIDE else 0
                if piece.row != home_row:
                    score += 8 if mine else -8

            # 进攻意识：这步能吃到什么
            for (tc, tr) in pseudo:
                target = board.grid[tr][tc]
                if target is not None and target.color != piece.color:
                    if mine:
                        my_threat += target.value // 12
                    else:
                        enemy_threat += target.value // 12
                # 压制将门：威胁到对方将周围
                if mine and (tc, tr) in enemy_king_zone:
                    score += 6

        score += (my_threat - enemy_threat)
        score += (my_moves - enemy_moves)

        # 将军奖励（当前直接把对方将死的攻势）
        if enemy_king is not None and board.is_square_attacked(
                enemy_king.col, enemy_king.row, color):
            score += 50
        return score
