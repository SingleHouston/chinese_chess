import os
import sys

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
if not sys.path or os.path.abspath(sys.path[0]) != PROJECT_DIR:
    sys.path.insert(0, PROJECT_DIR)

from game import ChineseChessGame

if __name__ == "__main__":
    game = ChineseChessGame()
    game.run()
