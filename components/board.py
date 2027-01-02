from dataclasses import dataclass
from typing import List, Optional, Tuple

from settings import *
from components.piece import Piece

Pos = Tuple[int, int]


@dataclass
class MoveRecord:
    piece: Piece
    from_pos: Pos
    to_pos: Pos
    captured: Optional[Piece]
    notation: str
    by_robot: bool = False  # 是否机器人走的（棋谱里加标记）


class Board:
    def __init__(self):
        self.grid: List[List[Optional[Piece]]] = []
        self.history: List[MoveRecord] = []
        self.reset()

    def reset(self):
        self.grid = [[None for _ in range(BOARD_COLS)] for _ in range(BOARD_ROWS)]
        self.history = []

        back_rank = [ROOK, HORSE, ELEPHANT, ADVISOR, KING, ADVISOR, ELEPHANT, HORSE, ROOK]
        for col, piece_type in enumerate(back_rank):
            self.grid[0][col] = Piece(piece_type, BLACK_SIDE, col, 0)
            self.grid[9][col] = Piece(piece_type, RED_SIDE, col, 9)

        for col in (1, 7):
            self.grid[2][col] = Piece(CANNON, BLACK_SIDE, col, 2)
            self.grid[7][col] = Piece(CANNON, RED_SIDE, col, 7)

        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = Piece(SOLDIER, BLACK_SIDE, col, 3)
            self.grid[6][col] = Piece(SOLDIER, RED_SIDE, col, 6)

    @staticmethod
    def opponent(color):
        return BLACK_SIDE if color == RED_SIDE else RED_SIDE

    @staticmethod
    def in_bounds(col, row):
        return 0 <= col < BOARD_COLS and 0 <= row < BOARD_ROWS

    def get_piece(self, col, row):
        if not self.in_bounds(col, row):
            return None
        return self.grid[row][col]

    def all_pieces(self, color=None):
        pieces = []
        for row in range(BOARD_ROWS):
            for col in range(BOARD_COLS):
                piece = self.grid[row][col]
                if piece is not None and (color is None or piece.color == color):
                    pieces.append(piece)
        return pieces

    def find_king(self, color):
        for piece in self.all_pieces(color):
            if piece.piece_type == KING:
                return piece
        return None

    def _in_palace(self, color, col, row):
        if col < 3 or col > 5:
            return False
        if color == RED_SIDE:
            return 7 <= row <= 9
        return 0 <= row <= 2

    def _crossed_river(self, color, row):
        return row <= 4 if color == RED_SIDE else row >= 5

    def get_pseudo_legal_moves(self, piece):
        moves = []
        col, row = piece.col, piece.row
        color = piece.color
        ptype = piece.piece_type

        def can_land(c, r):
            if not self.in_bounds(c, r):
                return False
            target = self.grid[r][c]
            return target is None or target.color != color

        if ptype == KING:
            for dc, dr in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                nc, nr = col + dc, row + dr
                if self._in_palace(color, nc, nr) and can_land(nc, nr):
                    moves.append((nc, nr))

            step = -1 if color == RED_SIDE else 1
            nr = row + step
            while self.in_bounds(col, nr):
                target = self.grid[nr][col]
                if target is not None:
                    if target.piece_type == KING and target.color != color:
                        moves.append((col, nr))
                    break
                nr += step

        elif ptype == ADVISOR:
            for dc, dr in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                nc, nr = col + dc, row + dr
                if self._in_palace(color, nc, nr) and can_land(nc, nr):
                    moves.append((nc, nr))

        elif ptype == ELEPHANT:
            for dc, dr in ((-2, -2), (2, -2), (-2, 2), (2, 2)):
                nc, nr = col + dc, row + dr
                if not self.in_bounds(nc, nr):
                    continue
                if color == RED_SIDE and nr < 5:
                    continue
                if color == BLACK_SIDE and nr > 4:
                    continue
                if self.grid[row + dr // 2][col + dc // 2] is not None:
                    continue
                if can_land(nc, nr):
                    moves.append((nc, nr))

        elif ptype == HORSE:
            jumps = [
                (-1, -2, 0, -1), (1, -2, 0, -1),
                (-1, 2, 0, 1), (1, 2, 0, 1),
                (-2, -1, -1, 0), (-2, 1, -1, 0),
                (2, -1, 1, 0), (2, 1, 1, 0),
            ]
            for dc, dr, bc, br in jumps:
                nc, nr = col + dc, row + dr
                if not self.in_bounds(nc, nr):
                    continue
                if self.grid[row + br][col + bc] is not None:
                    continue
                if can_land(nc, nr):
                    moves.append((nc, nr))

        elif ptype == ROOK:
            for dc, dr in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                nc, nr = col + dc, row + dr
                while self.in_bounds(nc, nr):
                    target = self.grid[nr][nc]
                    if target is None:
                        moves.append((nc, nr))
                    else:
                        if target.color != color:
                            moves.append((nc, nr))
                        break
                    nc += dc
                    nr += dr

        elif ptype == CANNON:
            for dc, dr in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                nc, nr = col + dc, row + dr
                jumped = False
                while self.in_bounds(nc, nr):
                    target = self.grid[nr][nc]
                    if not jumped:
                        if target is None:
                            moves.append((nc, nr))
                        else:
                            jumped = True
                    else:
                        if target is not None:
                            if target.color != color:
                                moves.append((nc, nr))
                            break
                    nc += dc
                    nr += dr

        elif ptype == SOLDIER:
            forward = -1 if color == RED_SIDE else 1
            candidates = [(col, row + forward)]
            if self._crossed_river(color, row):
                candidates.extend([(col - 1, row), (col + 1, row)])
            for nc, nr in candidates:
                if can_land(nc, nr):
                    moves.append((nc, nr))

        return moves

    def is_square_attacked(self, col, row, by_color):
        for piece in self.all_pieces(by_color):
            if (col, row) in self.get_pseudo_legal_moves(piece):
                return True
        return False

    def attackers_of(self, col, row, by_color):
        """返回所有攻击指定格子的 by_color 方棋子列表"""
        return [piece for piece in self.all_pieces(by_color)
                if (col, row) in self.get_pseudo_legal_moves(piece)]

    def is_in_check(self, color):
        king = self.find_king(color)
        if king is None:
            return True
        return self.is_square_attacked(king.col, king.row, self.opponent(color))

    def _shuttle_forbidden(self, color):
        """反复棋禁令：某方最近三步形成 A->B->A->B 往返时，下一步禁止再走 B->A。

        两条豁免：
        - 仅约束主动方：位于 B 的棋子正被对方攻击（被追击逃窜）时不适用
        - 死局豁免：禁掉后没有任何其它合法走法时不适用，避免卡死

        返回被禁止的 (from_pos, to_pos) 走法集合。
        """
        own = [r for r in self.history if r.piece.color == color]
        if len(own) < 3:
            return set()
        m1, m2, m3 = own[-3], own[-2], own[-1]
        if not (m2.from_pos == m1.to_pos and m2.to_pos == m1.from_pos
                and m3.from_pos == m2.to_pos and m3.to_pos == m2.from_pos):
            return set()
        # 被动方豁免：棋子正被追击，只是逃命
        if self.is_square_attacked(m3.to_pos[0], m3.to_pos[1],
                                   self.opponent(color)):
            return set()
        forbidden = {(m3.to_pos, m3.from_pos)}  # 禁止下一步 B->A
        # 死局豁免：该棋子被形势所逼无其它走法时，不冻结它
        piece = self.grid[m3.to_pos[1]][m3.to_pos[0]]
        if piece is not None and not self._piece_has_alternative(piece, forbidden):
            return set()
        return forbidden

    def _piece_has_alternative(self, piece, forbidden):
        """该棋子除被禁走法外是否还有其它合法走法（用核心校验，避免递归）"""
        for to in self.get_pseudo_legal_moves(piece):
            if (piece.pos, to) in forbidden:
                continue
            if self._is_legal_core(piece, to[0], to[1]):
                return True
        return False

    def _is_legal_core(self, piece, to_col, to_row):
        """物理合法性 + 王安全（不含反复棋禁令，供死局判断复用避免递归）"""
        if self.get_piece(piece.col, piece.row) is not piece:
            return False
        if (to_col, to_row) not in self.get_pseudo_legal_moves(piece):
            return False

        from_col, from_row = piece.col, piece.row
        captured = self.grid[to_row][to_col]

        self.grid[from_row][from_col] = None
        self.grid[to_row][to_col] = piece
        piece.col, piece.row = to_col, to_row

        legal = not self.is_in_check(piece.color)

        piece.col, piece.row = from_col, from_row
        self.grid[from_row][from_col] = piece
        self.grid[to_row][to_col] = captured
        return legal

    def is_legal_move(self, piece, to_col, to_row):
        if not self._is_legal_core(piece, to_col, to_row):
            return False
        # 反复棋禁令
        if (piece.pos, (to_col, to_row)) in self._shuttle_forbidden(piece.color):
            return False
        return True

    def get_legal_moves(self, piece):
        moves = [
            (c, r) for c, r in self.get_pseudo_legal_moves(piece)
            if self.is_legal_move(piece, c, r)
        ]
        forbidden = self._shuttle_forbidden(piece.color)
        if forbidden:
            moves = [m for m in moves if (piece.pos, m) not in forbidden]
        return moves

    def has_legal_moves(self, color):
        for piece in self.all_pieces(color):
            if self.get_legal_moves(piece):
                return True
        return False

    def _file_str(self, color, col):
        if color == RED_SIDE:
            return CHINESE_NUMERALS[BOARD_COLS - 1 - col]
        return str(col + 1)

    def _num_str(self, color, num):
        if color == RED_SIDE:
            return CHINESE_NUMERALS[num - 1]
        return str(num)

    def format_notation(self, piece, to_col, to_row):
        label = piece.label
        color = piece.color
        ptype = piece.piece_type
        col, row = piece.col, piece.row

        same_file = sorted(
            [p for p in self.all_pieces(color) if p.piece_type == ptype and p.col == col],
            key=lambda p: p.row,
            reverse=(color == BLACK_SIDE),
        )

        if len(same_file) == 2:
            prefix = ('前' if same_file[0] is piece else '后') + label
        elif len(same_file) == 3:
            idx = same_file.index(piece)
            prefix = ('前', '中', '后')[idx] + label
        else:
            prefix = label + self._file_str(color, col)

        dc = to_col - col
        dr = to_row - row
        forward = (dr < 0) if color == RED_SIDE else (dr > 0)

        if dc == 0:
            action = '进' if forward else '退'
            if ptype in (KING, ROOK, CANNON, SOLDIER):
                return prefix + action + self._num_str(color, abs(dr))
            return prefix + action + self._file_str(color, to_col)

        if dr == 0:
            return prefix + '平' + self._file_str(color, to_col)

        action = '进' if forward else '退'
        return prefix + action + self._file_str(color, to_col)

    def make_move(self, piece, to_col, to_row):
        if not self.is_legal_move(piece, to_col, to_row):
            return None

        notation = self.format_notation(piece, to_col, to_row)
        from_pos = (piece.col, piece.row)
        captured = self.grid[to_row][to_col]

        self.grid[from_pos[1]][from_pos[0]] = None
        self.grid[to_row][to_col] = piece
        piece.col, piece.row = to_col, to_row

        record = MoveRecord(piece, from_pos, (to_col, to_row), captured, notation)
        self.history.append(record)
        return record

    def undo(self):
        if not self.history:
            return None

        record = self.history.pop()
        from_col, from_row = record.from_pos
        to_col, to_row = record.to_pos

        record.piece.pos = record.from_pos
        self.grid[from_row][from_col] = record.piece
        self.grid[to_row][to_col] = record.captured
        return record

    def captured_by(self, color):
        return [r.captured for r in self.history if r.captured is not None and r.piece.color == color]

    def material_score(self, color):
        return sum(p.value for p in self.captured_by(color) if p.piece_type != KING)
