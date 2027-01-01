# 项目说明

## 项目概览

这是一个用 Python 和 Pygame 编写的本地中国象棋桌面游戏，直接运行源码。它支持本地双人对弈和人机对弈，包含完整的棋盘绘制、棋子走法与自将检查、将军/将死/困毙判断、吃子得分、中文棋谱、悔棋、暂停、音效、背景音乐和中英文界面。

AI 完全在本地运行，使用迭代加深 Alpha-Beta 搜索、静止期搜索和局面评估，不调用外部模型或服务。另有本地 JSON 开局库，根据机器人历史对局的胜负调整开局选棋。

项目不是 Python 包、Web 服务或客户端/服务器程序；没有网络对局、数据库或账号系统。

主要显示模式：

- 单窗口、单棋盘。
- 单窗口、双棋盘：左侧是红方紧凑视角，右侧是黑方完整视角和侧边栏。
- 双独立窗口：有副屏时优先使用两个 SDL 窗口；初始化失败或只有一个显示器时退回单窗口双棋盘。

`readme.md` 是用户文档，记录运行方法和快捷键。本文件面向修改代码的 AI 编程代理。

## 技术栈与配置现状

- 语言：Python。
- 第三方运行依赖：`pygame`。标准库主要用于原生窗口互操作、AI 后台线程、随机数、深拷贝、JSON 持久化和临时 WAV 合成等。
- 本文件更新时已用 Python 3.13.14、Pygame 2.6.1（SDL 2.28.4）验证语法编译、基础规则、初级 AI 走法和 dummy 驱动渲染；仓库没有声明最低或最高版本。
- 没有 `pyproject.toml`、`setup.py`、`setup.cfg`、`requirements.txt`、锁文件、Makefile、Dockerfile 或 CI 配置。
- 没有构建、打包或发布流程；正常运行不需要生成代码或编译扩展。
- 没有自动化测试目录、测试配置、lint、格式化或类型检查配置。
- `.gitignore` 忽略 `__pycache__/`、`*.py[cod]`、`.vscode/` 和运行时生成的 `res/ai_book.json`。
- `.gitattributes` 对文本启用自动转换并统一 LF，对 WAV、MP3、JPG、PNG 标记为二进制。
- `readme.md` 提到 VS Code F5 启动，但 `.vscode/` 被忽略，仓库中没有可复用的 launch/task 配置。

主要运行配置集中在 `settings.py`：

- `DUAL_SCREEN=True`：默认启用双棋盘。
- `TWO_WINDOW=True`：双棋盘启用时优先尝试双窗口。
- `DEFAULT_LANG="zh"`：默认中文界面。
- `FIXED_MAXIMIZED=True`：窗口最大化并采用固定窗口路径；为 `False` 时使用可缩放窗口。
- `SWAP_SCREENS=False`：启动时是否对调红黑窗口的目标屏幕。
- `ROBOT_SIDE='black'`：机器人默认执黑；可设为 `None`、`'red'` 或 `'black'`。
- `ROBOT_DIFFICULTY="medium"`：默认中级；可选 `easy`、`medium`、`hard`。
- `ROBOT_TIMEOUT=4.0`：机器人后台思考的全局看门狗超时，超时后使用快速合法走法兜底。
- 同文件还定义固定画布、棋盘和侧边栏尺寸、颜色、棋子类型/名称/价值以及双语操作说明。

`DEBUG` 控制双窗口和 SDL 呈现的附加诊断日志。`print_function_name` 装饰器不受 `DEBUG` 控制，当前会无条件打印被装饰的方法名。

## 安装与运行

在项目根目录执行：

```bash
python -m pip install pygame
python ChineseChess.py
```

推荐使用 `python ChineseChess.py`，不要依赖当前 shell 的其他工作目录。入口 `ChineseChess.py` 会把项目根目录插入 `sys.path`，然后创建 `ChineseChessGame` 并调用 `run()`；`game.py` 也可直接运行。

无需 build 命令。可用以下命令做语法编译检查：

```bash
python -m compileall -q ChineseChess.py decorator.py game.py settings.py components
```

该命令会写入已被 Git 忽略的 `__pycache__`。

WSL/Ubuntu 下若中文显示为问号，按 `readme.md` 安装 Noto CJK 字体：

```bash
sudo apt update
sudo apt install fonts-noto-cjk
```

### 用户操作

- 鼠标左键：选择棋子、走子、操作按钮和棋谱滚动条。
- 鼠标滚轮：滚动棋谱。
- Enter：开始/暂停；对局结束后重开并立即运行。
- U：悔棋；运行中可用，对局结束后也可用。人机模式下一次回退到人类回合。
- R：重新开始并立即进入运行状态。
- M：静音切换。
- L：中英文切换，也可点击“中/EN”按钮。
- A：人机模式循环，顺序为关闭 → 初级 → 中级 → 高级 → 关闭；启用时使用配置的执棋方，若 `ROBOT_SIDE` 为 `None` 或无效值则默认执黑。
- B：双窗口模式下对调两个窗口显示的红黑视角，窗口本身不移动。
- D：单棋盘/双棋盘切换。
- T：双棋盘/双窗口切换；无副屏时不会启用双窗口。
- ESC：退出。

双棋盘模式下，每个视角只允许操作当前回合对应的本方棋子；轮到机器人时会忽略人类对棋盘的操作，但语言、声音和暂停等按钮仍可使用。

## 代码结构与职责

```text
chinese_chess/
├── ChineseChess.py       # 推荐入口；修正 sys.path，创建并运行游戏
├── game.py              # 游戏状态、事件循环、AI 调度、显示模式、SDL/Win32 双窗口
├── settings.py          # 全局常量、默认选项、棋子数据和双语文案/快捷键说明
├── decorator.py         # print_function_name 调试输出装饰器
├── components/
│   ├── board.py         # 棋盘状态、规则、合法着法、中文棋谱、走子/悔棋、吃子得分
│   ├── piece.py         # Piece 数据、属性和棋子绘制
│   ├── ai.py            # 三档 AI、Alpha-Beta、静止期搜索和局面评估
│   ├── ai_book.py       # 开局局面编码、加权选棋、胜负记录及 JSON 持久化
│   ├── ui.py            # 字体选择、双语 UI、坐标变换、棋盘/侧边栏/棋谱绘制
│   ├── resources.py     # 按钮图片加载、缩放及加载失败时的绘制型备用图标
│   └── audio.py         # 音效/音乐、静音、木质落子音随机播放及缺文件时合成
└── res/                 # 本地 JPG/WAV/MP3 资源及运行时生成的 ai_book.json
```

`components/` 没有 `__init__.py`，按当前以项目根目录为导入根路径的方式工作。模块使用 `from components... import ...` 和 `from settings import *` 的绝对导入风格；修改导入时须保持直接运行入口可用。

### 核心数据流

1. `ChineseChessGame.run()` 调用 `new_game()`，初始为暂停状态，随后以最高 60 FPS 泵事件。
2. 鼠标/键盘事件更新 `Board`、`UI`、`AudioManager` 或游戏状态。
3. 每帧调用 `_run_robot()`，安排或接收 AI 走法；只有轮到机器人、游戏未暂停且未结束时才思考。
4. `_state_dirty` 标记内容变化，`_scale_dirty` 标记尺寸变化；只有需要时才重画或缩放，避免空闲帧和两个窗口的持续全量复制。
5. `UI` 把固定尺寸虚拟画布渲染到窗口视口；黑方视角只做显示坐标翻转，不改变 `Board` 的逻辑坐标。
6. 双窗口时两个视角分别绘制和呈现；单窗口双棋盘使用一张组合画布。

### 棋盘与规则约定

- 棋盘为 9 列、10 行，逻辑坐标统一为 `(col, row)` 且从 0 开始。
- 黑方初始底线在 `row=0`，红方初始底线在 `row=9`；红方向行号减小方向前进。
- `Piece` 是可变对象，`Board.grid` 与走子历史共享棋子对象；走子/悔棋时必须同步 `grid` 和棋子的 `col`、`row`。
- `get_pseudo_legal_moves()` 只生成棋子规则允许的候选；`get_legal_moves()` 和 `is_legal_move()` 还通过临时走子排除自将。
- 已实现宫、象眼/不过河、马腿、炮架、兵过河、将帅照面和自将检查。
- `make_move()` 成功返回 `MoveRecord`，失败返回 `None`；记录包含起止位置、被吃棋子、中文棋谱和是否由机器人走子。
- `undo()` 只撤销最后一步并恢复被吃棋子；`ChineseChessGame.undo_move()` 负责同步回合、选择状态、游戏结束状态以及人机模式下的连续回退。
- `captured_by()` 与 `material_score()` 从历史记录计算吃子和分数，将帅不计入物质分。
- `game.py` 在擒将或对方无合法走法时结束对局；无合法走法再按是否被将军区分将死和困毙。

修改规则时，应同时检查合法性过滤、终局判断、AI 搜索、棋谱和悔棋，不能只改候选走法。

### AI 与开局库

`components/ai.py` 的 `LEVELS` 是难度参数的实际来源：

- 初级：1 层，搜索时限 0.4 秒，评分带随机扰动。
- 中级：最多 3 层，搜索时限 1.2 秒。
- 高级：最多 6 层，搜索时限 2.0 秒，并启用王安全、机动性、子力出动和进攻等扩展评估。

搜索从 1 层开始迭代加深，只采纳完整搜索完的深度结果；吃子按 MVV-LVA 思路排序，叶子节点使用静止期搜索继续展开吃子。AI 内部用 `_fast_make()`/`_fast_undo()` 修改棋盘，不生成正式历史记录，修改搜索时必须保证所有退出路径都恢复棋盘。

`ChineseChessGame` 的 AI 调度要点：

- 思考在 daemon 后台线程中执行，线程只接收 `copy.deepcopy(self.board)` 的快照，避免直接修改真实棋盘。
- `_robot_gen` 是任务代数；重开、悔棋、关闭人机或超时后，旧结果会被丢弃。
- 看门狗超过 `ROBOT_TIMEOUT` 后，优先选择吃掉最高价值棋子的合法走法，否则随机选择合法走法；无棋可走时结束对局。
- 人机走子在 `MoveRecord.by_robot` 中标记，界面棋谱用 `◆` 显示。

`OpeningBook` 只处理双方合计前 12 步内的机器人走法。它按完整棋盘和行棋方编码局面，用 Laplace 平滑后的历史胜率加权随机选棋，并只从当前合法走法中选择。对局结束时把本局记录的机器人开局走法按胜/负写回 `res/ai_book.json`，保存采用同目录临时文件加 `os.replace()`。读取或保存失败不会阻止游戏运行。

该 JSON 是本地学习数据且已被 `.gitignore` 忽略，不要把它当作静态资源或自动化测试 fixture。修改开局库时同时检查查询、合法性过滤、悔棋时的 trace 回退、终局记账和文件失败回退。

### 显示与平台细节

`game.py` 不只是普通游戏循环，还包含底层窗口实现：

- `_SdlRuntime` 通过 `ctypes` 加载 Pygame 自带的 SDL2 动态库，并声明原生函数签名。
- `_SecondWindow` 直接操作 SDL window/surface，读取原生结构体偏移并按 pitch 复制像素。
- `DualView` 管理红/黑窗口、显示器定位、鼠标坐标、缩放、关闭事件和视角内容对调。
- Windows 使用 Win32 DPI、显示器、HWND、客户区坐标和最大化 API；其他平台使用 SDL 回退路径，非 Windows 双窗口默认对调视角内容以适应 WSLg/Wayland 的窗口摆放。
- 鼠标坐标必须经过“窗口本地坐标 → 固定画布坐标 → 棋盘逻辑坐标”转换。修改布局时同步检查 `_fit_viewport()`、`_window_to_canvas()`、`_to_canvas()`、`UI.pixel_to_board()` 及黑方翻转。
- 固定最大化、双屏和不同 DPI 是已有实现重点；相关改动需要真实窗口验证，导入成功不足以证明正确。

字体由 `components/ui.py` 选择：Windows 优先检查已知中文字体文件，再查系统字体；字体索引访问有异常兜底。界面新增文案时应同步更新 `TEXTS` 的中英文条目；新增操作说明应更新 `settings.py` 的 `INSTRUCTIONS`，并视需要更新 `readme.md`。

### 资源与音频

- 资源目录通过 `__file__` 推导，不依赖进程当前目录。
- `ResourceManager` 当前加载 `sound_on.jpg`、`sound_off.jpg`、`play.jpg`、`pause.jpg`，失败时生成备用图标。
- `AudioManager` 当前加载 ReadyGo、Pause、DelLines、Pass、lost、GAMEOVER 音效、三种 `wood_move*.wav` 和 `ChineseChess_Guzheng_BGM.wav`。
- 普通走子随机播放木质落子音且避免连续重复；样本不可用时在系统临时目录合成 WAV，合成失败时再回退到 DelLines 音效。
- 音频设备或单个资源加载失败会打印错误并尽量继续运行。
- `res/BackgroundMusict_...mp3` 当前没有被运行代码引用。
- 文件名大小写和后缀应保持原样，避免在大小写敏感平台上失效。

## 代码风格与修改约定

- 注释、文档字符串和项目文档主要使用中文；新增说明沿用中文，界面用户文案保持中英双语。
- 使用 4 空格缩进，类名采用 PascalCase，函数/变量采用 snake_case，常量采用 UPPER_SNAKE_CASE。
- 保持现有小型类加模块级辅助函数的组织方式，不为简单改动引入新的框架或架构层。
- `settings.py` 是共享常量中心；现有模块普遍通配导入它。新增共享常量沿用这一模式，避免循环导入。
- `board.py` 使用 `dataclass` 和类型别名/类型标注；其他模块较动态。局部修改应匹配所在文件，不做无关的全仓风格改写。
- 资源、音频、字体、AI 和原生窗口代码包含面向实际故障的回退逻辑；修改时保留可运行回退，并让错误信息足够定位问题。
- 若新增用户可见操作，同步更新快捷键处理、`INSTRUCTIONS` 和 `readme.md`。
- 修改 AI 调度时保持界面事件泵不阻塞，并检查暂停、重开、悔棋、难度切换和超时后是否还会错误落地旧走法。

## 测试与验证

仓库目前没有自动化测试，也没有声明测试依赖；不要假定 `pytest` 已安装或存在标准测试命令。本文件更新时已通过：

- 上述 `compileall` 语法编译。
- `Board` 初始化 32 枚棋子、合法兵步、走子和悔棋的内联断言。
- 初级 AI 返回合法黑方走法且不改变输入棋盘的内联断言。
- 在 dummy 视频/音频驱动下创建 `ChineseChessGame`、开始游戏并执行一次真实渲染。

基础规则可用内联断言检查：

```bash
python - <<'PY'
from components.board import Board
from settings import RED_SIDE

board = Board()
assert len(board.all_pieces()) == 32
soldier = board.get_piece(0, 6)
assert soldier.color == RED_SIDE
assert (0, 5) in board.get_legal_moves(soldier)
record = board.make_move(soldier, 0, 5)
assert record is not None and board.get_piece(0, 5) is soldier
assert board.undo() is record
assert board.get_piece(0, 6) is soldier
assert board.get_piece(0, 5) is None and not board.history
print("Board checks passed")
PY
```

无显示器环境下可用 Bash 做冒烟验证：

```bash
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python - <<'PY'
import pygame
from game import ChineseChessGame

game = ChineseChessGame()
try:
    game.new_game()
    game.toggle_pause()
    assert not game.is_paused
    game.update_display()
finally:
    game._teardown_windows()
    game.audio.stop_music()
    pygame.quit()
PY
```

该检查不验证真实 SDL 第二窗口、显示器定位、声音输出或字体观感。按改动范围补充验证：

- 规则改动：用 `Board` 内联断言覆盖马腿、象眼、炮架、兵过河、宫、将帅照面、自将、将死/困毙、棋谱及悔棋恢复。
- AI 改动：确认三档均能返回当前方合法走法，输入快照搜索前后完全一致；实际对局检查暂停/恢复、A 键循环、后台结果落地、超时兜底和人机悔棋。
- 开局库改动：使用临时 JSON 路径验证读取、合法走法过滤、胜负写入和损坏文件回退，避免污染玩家的 `res/ai_book.json`。
- UI 改动：实际启动游戏，检查点击、棋谱滚动、暂停/重开、中英文切换和窗口缩放。
- 双窗口改动：在真实双显示器环境检查 D/T/B、两侧各自只能操作本方、黑窗关闭、焦点、最大化及不同 DPI。
- 音频改动：检查首次播放、连续落子、吃子、静音恢复、暂停/继续和无音频设备启动。
- 资源改动：从项目根目录启动，并验证加载失败时的备用路径。

不要仅为让无头检查通过而删除真实窗口逻辑；无头结果和真实交互结果应分别报告。

## 部署、安全与外部边界

- 当前交付方式就是检出源码、安装 Pygame、运行入口；没有安装器、自动更新、服务进程或部署目标。
- 程序运行时不访问网络，不读取远程配置，也没有凭据处理流程；AI 不需要 API key 或外部模型文件。
- 输入来自本地鼠标、键盘和窗口事件；静态资源来自仓库 `res/`，字体来自本机。
- 运行时写入主要包括 `res/ai_book.json`、其临时保存文件和系统临时目录中的合成 WAV；测试应避免覆盖真实开局学习数据。
- 原生互操作是主要兼容性和安全边界：SDL 函数签名、结构体布局、指针和像素内存复制必须与目标 Pygame/SDL 构建一致。修改这些代码后必须做实际平台测试。
- AI 后台线程通过棋盘快照和任务代数隔离搜索；修改共享状态或结果传递时，应检查线程生命周期及重开、退出、超时之间的交互。
- 入口会修改 `sys.path`，SDL 加载会优先使用 Pygame 安装目录；排错时应确认实际运行的 Python、Pygame 和 SDL 来自预期环境。
