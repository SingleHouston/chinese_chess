# 游戏常量配置
DEBUG = False  # 打印双窗口诊断日志（排查问题时改 True）
DUAL_SCREEN = True      # 双棋盘模式：红/黑双方各自正向显示
TWO_WINDOW = True       # 有副屏时：红方主屏、黑方副屏两个独立窗口；无副屏自动退回单屏双棋盘
DEFAULT_LANG = "zh"     # 界面语言: "zh" 中文 / "en" English（游戏内可按 L 或点击 中/EN 按钮切换）
FIXED_MAXIMIZED = True  # 双窗口时红/黑各占一块屏并最大化
GOLDEN_WINDOW = False   # 单窗口(单棋盘)启动：True=黄金分割比例窗口 / False=直接最大化
WINDOW_TOP = True       # 启动窗口显示在屏幕最上方（水平居中）；False 则整体居中
SWAP_SCREENS = False    # 红黑窗口屏幕对调（实际接线/枚举顺序与预期相反时改 True，游戏内按 B 也可切换）
ROBOT_SIDE = 'black'    # 机器人执棋方: None=关闭人机 / 'red' / 'black'（游戏内按 A 切换难度/关闭）
ROBOT_DIFFICULTY = "easy"    # 机器人难度（启动人机对弈默认初级）: "easy" 初级 / "medium" 中级 / "hard" 高级
ROBOT_TIMEOUT = 4.0          # 机器人思考超时（秒），超时未出招则用快速走法顶替；无棋可走判负
UNDO_LIMIT = 2               # 每局最多悔棋次数（仅人人对弈）

# 颜色定义
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
RED = (220, 40, 30)
DARK_RED = (160, 20, 15)
GREEN = (0, 200, 80)
YELLOW = (238, 238, 0)
GRAY = (140, 140, 140)
EMPTY_FILLED_COLOR = (50, 50, 50)

# 棋盘与棋子配色
WOOD_LIGHT = (232, 190, 125)
WOOD_DARK = (196, 142, 76)
WOOD_FRAME = (122, 72, 32)
WOOD_LINE = (70, 40, 18)
PIECE_FACE = (246, 222, 176)
PIECE_EDGE = (150, 96, 42)
PIECE_SHADOW = (40, 24, 10)
HIGHLIGHT_COLOR = (255, 230, 60)
LEGAL_DOT_COLOR = (40, 140, 60)
CAPTURE_RING_COLOR = (220, 40, 30)

# 游戏区域设置
LEFT_PANEL_COL = 8    # 左侧规则面板宽度(方块单位，图示棋子走法与胜负)
PLAY_AREA_COL = 14    # 游戏区域宽度(方块单位)
PLAY_AREA_ROW = 20    # 游戏区域高度(方块单位)
SIDEBAR_COL = 8       # 侧边栏宽度(方块单位)
BASE_BLOCK_SIZE = 40  # 基础方块尺寸
CANVAS_WIDTH = (LEFT_PANEL_COL + PLAY_AREA_COL + SIDEBAR_COL) * BASE_BLOCK_SIZE
CANVAS_HEIGHT = PLAY_AREA_ROW * BASE_BLOCK_SIZE
MIN_WINDOW_HEIGHT = 480
MIN_WINDOW_WIDTH = MIN_WINDOW_HEIGHT * CANVAS_WIDTH // CANVAS_HEIGHT

# 棋盘网格设置
BOARD_COLS = 9
BOARD_ROWS = 10
CELL_SIZE = 60
BOARD_LEFT = (LEFT_PANEL_COL * BASE_BLOCK_SIZE
              + (PLAY_AREA_COL * BASE_BLOCK_SIZE - (BOARD_COLS - 1) * CELL_SIZE) // 2)
BOARD_TOP = 120
FRAME_PADDING = 24
PIECE_RADIUS = 26

# 界面颜色
BACKGROUND_COLOR = BLACK
BORDER_COLOR = WHITE
NOTES_COLOR = RED
SCORE_COLOR = YELLOW

# 玩家与棋子类型
RED_SIDE = 'red'
BLACK_SIDE = 'black'

KING = 'K'
ADVISOR = 'A'
ELEPHANT = 'E'
HORSE = 'H'
ROOK = 'R'
CANNON = 'C'
SOLDIER = 'S'

PIECE_LABELS = {
    RED_SIDE: {
        KING: '帅',
        ADVISOR: '仕',
        ELEPHANT: '相',
        HORSE: '马',
        ROOK: '车',
        CANNON: '炮',
        SOLDIER: '兵',
    },
    BLACK_SIDE: {
        KING: '将',
        ADVISOR: '士',
        ELEPHANT: '象',
        HORSE: '马',
        ROOK: '车',
        CANNON: '砲',
        SOLDIER: '卒',
    },
}

PIECE_VALUES = {
    KING: 10000,
    ROOK: 600,
    CANNON: 300,
    HORSE: 270,
    ELEPHANT: 120,
    ADVISOR: 120,
    SOLDIER: 60,
}

CHINESE_NUMERALS = ['一', '二', '三', '四', '五', '六', '七', '八', '九']

# 游戏指令: (按键, 中文说明, 英文说明)；按键列是鼠标动作时用 (中, 英) 元组
INSTRUCTIONS = [
    (("点击", "Click"), "选择/走子", "Select/Move"),
    ("Enter", "开始/暂停", "Start/Pause"),
    ("U", "悔棋", "Undo Move"),
    ("R", "重新开始", "Restart"),
    ("M", "静音", "Mute"),
    ("L", "语言切换", "Language"),
    ("B", "视角对调", "Swap Views"),
    ("A", "人机/难度", "AI/Level"),
    ("0-3", "人人/初/中/高", "Mode: PvP/E/M/H"),
    ("C", "提示开关", "Hints"),
    ("D", "双棋盘切换", "Dual View"),
    ("T", "双窗口切换", "Two Windows"),
    ("ESC", "退出", "Quit"),
]
