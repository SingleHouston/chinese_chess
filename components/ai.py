"""中国象棋 AI：迭代加深 Alpha-Beta + 静止期搜索 + 三档难度

- easy   初级：只看 1 层（眼前得失），带随机性，适合新手
- medium 中级：最多 3 层 + 静止期搜索（吃子算到底，基本不送子）
- hard   高级：最多 6 层迭代加深 + 静止期搜索 + 王安全/布局/进攻评估

关键设计：
- 迭代加深：从 1 层开始逐层加深，每层完整搜完才采纳结果；
  超时就用上一个完整深度的最佳走法，绝不使用搜了一半的垃圾分
- 静止期搜索(Quiescence)：叶子节点不直接静态评分，而是把双方
  连续吃子算完再评分，避免"看不到自己刚走的子被吃"的送子行为
- 王安全评估：老将出九宫扣大分，士象齐全有防守加成
"""
import random
import time

from settings import *

MATE_SCORE = 100000
INF = MATE_SCORE * 10

LEVELS = {
    "easy":   {"depth": 1, "time": 0.4, "jitter": 60, "rich_eval": False},
    "medium": {"depth": 3, "time": 1.2, "jitter": 0,  "rich_eval": False},
    "hard":   {"depth": 6, "time": 2.0, "jitter": 0,  "rich_eval": True},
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

# 王的位置奖励（红方视角）：待在家里分最高，出九宫扣大分
_KING_BONUS = (
    (0, 0, 0, -80, -80, -80, 0, 0, 0),
    (0, 0, 0, -60, -60, -60, 0, 0, 0),
    (0, 0, 0, -40, -40, -40, 0, 0, 0),
    (0, 0, 0, -20, -20, -20, 0, 0, 0),
    (0, 0, 0, 0, 0, 0, 0, 0, 0),
    (0, 0, 0, 0, 0, 0, 0, 0, 0),
    (0, 0, 0, 0, 0, 0, 0, 0, 0),
    (0, 0, 0, 5, 8, 5, 0, 0, 0),
    (0, 0, 0, 10, 12, 10, 0, 0, 0),
    (0, 0, 0, 15, 20, 15, 0, 0, 0),
)


class _SearchTimeout(Exception):
    """搜索超时：立即中断整棵搜索树，外层用上一完整深度的结果"""


class ChessAI:
    def __init__(self, level="medium"):
        self.nodes = 0
        self._deadline = 0.0
        self._rng = random.Random()
        self.set_level(level)

    def set_level(self, level):
        cfg = LEVELS.get(level, LEVELS["medium"])
        self.level = level if level in LEVELS else "medium"
        self.max_depth = cfg["depth"]
        self.time_limit = cfg["time"]
        self.jitter = cfg["jitter"]
        self.rich_eval = cfg["rich_eval"]

    # ---------- 对外接口 ----------
    def choose_move(self, board, color):
        """返回 (from_pos, to_pos)；无棋可走返回 None

        迭代加深：1 -> max_depth 逐层搜索，每层完整搜完才更新最佳；
        超时中断当前层，返回上一完整深度的结果。
        """
        moves = self._ordered_moves(board, color)
        if not moves:
            return None
        self._deadline = time.monotonic() + self.time_limit
        self.nodes = 0
        best = None       # (from, to)
        best_score = -INF
        for depth in range(1, self.max_depth + 1):
            try:
                score, move, ordered = self._search_root(board, color, depth, moves)
            except _SearchTimeout:
                break
            if move is not None:
                best, best_score = move, score
                moves = ordered  # PV 排序：最佳走法排最前，加速下一层剪枝
            if best_score >= MATE_SCORE - 100:
                break  # 已找到必杀，不用继续加深
        if best is None:
            # 极端兜底：任何合法走法都比不走强
            best = (moves[0][0].pos, moves[0][1])
        return best

    def _search_root(self, board, color, depth, moves):
        """按指定深度完整搜索全部根走法；返回 (best_score, best_move, 排序后的走法)"""
        alpha = -INF
        best = None
        best_score = -INF
        scored = []
        forbidden = board._shuttle_forbidden(color)  # 反复棋禁令（根节点过滤）
        for piece, to in moves:
            frm = piece.pos
            if (frm, to) in forbidden:
                continue
            state = self._fast_make(board, piece, to)
            try:
                if board.is_in_check(color):  # 送将，非法
                    continue
                score = -self._search(board, depth - 1, -INF, -alpha,
                                      board.opponent(color), 1)
            finally:
                self._fast_undo(board, state)
            scored.append((score, (piece, to)))
            # 用 None 兜底，分数恰好 -INF（唯一活棋必败）也必须能选中
            if best is None or score > best_score:
                best_score, best = score, (frm, to)
            alpha = max(alpha, best_score)
        scored.sort(key=lambda s: s[0], reverse=True)
        ordered = [(p, t) for _, (p, t) in scored]
        return best_score, best, ordered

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
            raise _SearchTimeout()
        if board.find_king(color) is None:
            return -MATE_SCORE + ply
        if depth == 0:
            return self._quiesce(board, alpha, beta, color, ply)

        moves = self._ordered_moves(board, color)
        if not moves:
            return -MATE_SCORE + ply  # 将死/困毙，ply 小者优先

        enemy = board.opponent(color)
        best = -INF
        for piece, to in moves:
            state = self._fast_make(board, piece, to)
            try:
                if board.is_in_check(color):
                    continue
                score = -self._search(board, depth - 1, -beta, -alpha, enemy, ply + 1)
            finally:
                self._fast_undo(board, state)
            if score > best:
                best = score
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break
        return best

    def _quiesce(self, board, alpha, beta, color, ply):
        """静止期搜索：叶子节点把连续吃子算到底，防止'送子看不见'"""
        self.nodes += 1
        if self.nodes % 128 == 0 and self._timed_out():
            raise _SearchTimeout()
        if board.find_king(color) is None:
            return -MATE_SCORE + ply

        stand_pat = self._evaluate(board, color)
        if stand_pat >= beta:
            return beta
        if stand_pat > alpha:
            alpha = stand_pat

        enemy = board.opponent(color)
        # 只展开吃子走法（吃大优先），带 delta 剪枝
        captures = []
        for piece in board.all_pieces(color):
            for to in board.get_pseudo_legal_moves(piece):
                target = board.grid[to[1]][to[0]]
                if target is not None:
                    captures.append((target.value, piece, to))
        captures.sort(key=lambda c: c[0], reverse=True)

        for victim_value, piece, to in captures:
            # delta 剪枝：吃了也追不回分差就不用算了
            if stand_pat + victim_value + 60 < alpha:
                continue
            state = self._fast_make(board, piece, to)
            try:
                if board.is_in_check(color):
                    continue
                score = -self._quiesce(board, -beta, -alpha, enemy, ply + 1)
            finally:
                self._fast_undo(board, state)
            if score >= beta:
                return beta
            if score > alpha:
                alpha = score
        return alpha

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
        row = piece.row if piece.color == RED_SIDE else BOARD_ROWS - 1 - piece.row
        if piece.piece_type == SOLDIER:
            return _SOLDIER_BONUS[row][piece.col]
        if piece.piece_type == HORSE:
            return _HORSE_BONUS[row][piece.col]
        if piece.piece_type == KING:
            # 老将出宫门扣大分，杜绝"无厘头出老将"
            return _KING_BONUS[row][piece.col]
        if piece.piece_type in (ROOK, CANNON):
            if piece.col == 4:
                return 10
            if piece.col in (3, 5):
                return 5
        return 0

    def _rich_eval(self, board, color):
        """高级评估：王安全 + 布局意识 + 进攻意识"""
        enemy = board.opponent(color)
        score = 0

        # 王安全：士象齐全有防守加成
        for ptype, bonus in ((ADVISOR, 12), (ELEPHANT, 12)):
            score += bonus * sum(1 for p in board.all_pieces(color) if p.piece_type == ptype)
            score -= bonus * sum(1 for p in board.all_pieces(enemy) if p.piece_type == ptype)

        # 机动性 + 威胁值 + 压制将门
        my_moves = enemy_moves = 0
        my_threat = enemy_threat = 0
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

            for (tc, tr) in pseudo:
                target = board.grid[tr][tc]
                if target is not None and target.color != piece.color:
                    if mine:
                        my_threat += target.value // 12
                    else:
                        enemy_threat += target.value // 12
                if mine and (tc, tr) in enemy_king_zone:
                    score += 6

        score += (my_threat - enemy_threat)
        score += (my_moves - enemy_moves)

        # 将军奖励（当前直接将军的攻势）
        if enemy_king is not None and board.is_square_attacked(
                enemy_king.col, enemy_king.row, color):
            score += 50
        return score
