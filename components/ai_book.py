"""机器人开局棋谱库：从实战中学习

原理很简单：每盘对局结束后，把机器人走过的开局走法和胜负结果
记录到本地 JSON 文件。下次遇到相同局面时，按历史胜率加权随机
选棋（胜率高的优先，但保留探索）。对局越多，开局选择越好。

注意：这只改进开局阶段的选棋，中残局强度仍由搜索引擎决定。
"""
import json
import os
import random

from settings import BLACK_SIDE


class OpeningBook:
    def __init__(self, path, max_plies=12):
        self.path = path
        self.max_plies = max_plies   # 只在前 max_plies 步（双方合计）内用棋谱
        self.data = {}
        self.load()

    # ---------- 持久化 ----------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                self.data = json.load(f)
        except Exception:
            self.data = {}

    def save(self):
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except Exception as exc:
            print(f"棋谱库保存失败: {exc}")

    # ---------- 局面与走法编码 ----------
    @staticmethod
    def board_key(board, color):
        """整个棋盘 + 行棋方 的唯一编码"""
        cells = []
        for row in board.grid:
            for p in row:
                if p is None:
                    cells.append(".")
                elif p.color == BLACK_SIDE:
                    cells.append(p.piece_type.lower())
                else:
                    cells.append(p.piece_type)
        return "".join(cells) + "|" + color

    @staticmethod
    def move_key(frm, to):
        return f"{frm[0]},{frm[1]}>{to[0]},{to[1]}"

    # ---------- 查询 ----------
    def pick(self, board, color):
        """从棋谱里按胜率加权随机挑一步；没有记录或超出开局阶段返回 None

        返回 (from_pos, to_pos) 或 None
        """
        if len(board.history) >= self.max_plies:
            return None
        entry = self.data.get(self.board_key(board, color))
        if not entry:
            return None
        # 只挑当前局面下合法的走法
        legal = set()
        for piece in board.all_pieces(color):
            for to in board.get_legal_moves(piece):
                legal.add((piece.pos, to))
        cands = []
        for frm, to in legal:
            stats = entry.get(self.move_key(frm, to))
            if stats:
                # Laplace 平滑胜率，作为抽选权重
                w = (stats["w"] + 1.0) / (stats["w"] + stats["l"] + 2.0)
                cands.append((w, frm, to))
        if not cands:
            return None
        total = sum(w for w, _, _ in cands)
        r = random.random() * total
        acc = 0.0
        for w, frm, to in cands:
            acc += w
            if r <= acc:
                return (frm, to)
        return (cands[0][1], cands[0][2])

    # ---------- 学习 ----------
    def record_game(self, trace, robot_won):
        """把一盘棋里机器人的开局走法记账：赢了就加胜场，输了加负场

        trace: [(board_key, move_key), ...]
        """
        if not trace:
            return
        for pos_key, move_key in trace:
            stats = self.data.setdefault(pos_key, {}).setdefault(
                move_key, {"w": 0, "l": 0})
            stats["w" if robot_won else "l"] += 1
        self.save()
