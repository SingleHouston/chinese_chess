# 项目说明

## 项目概览

这是一个用 Python 和 Pygame 编写的本地双人中国象棋桌面游戏。它包含完整的棋盘绘制、棋子走法与自将检查、将军/将死/困毙判断、吃子得分、中文棋谱、悔棋、暂停、音效、背景音乐和中英文界面。

项目直接运行源码，不是 Python 包、Web 服务或客户端/服务器程序；没有 AI 对手、网络对局、数据库或账号系统。

主要显示模式：

- 单窗口、单棋盘。
- 单窗口、双棋盘：左侧是红方紧凑视角，右侧是黑方完整视角和侧边栏。
- 双独立窗口：有副屏时红方主屏、黑方副屏；初始化失败或只有一个显示器时退回单窗口双棋盘。

`readme.md` 是现有用户文档，记录了运行方法和快捷键。本文件面向修改代码的 AI 编程代理。

## 技术栈与配置现状

- 语言：Python。
- 唯一文档化的第三方依赖：`pygame`。当前代码还直接使用 Python 标准库中的 `ctypes`、`dataclasses`、`typing`、`tempfile`、`wave` 等。
- 当前环境已用 Python 3.13.14、Pygame 2.6.1（SDL 2.28.4）验证启动和渲染；仓库没有声明最低或最高版本。
- 没有 `pyproject.toml`、`setup.py`、`setup.cfg`、`requirements.txt`、锁文件、Makefile、Dockerfile 或 CI 配置。
- 没有构建、打包或发布流程；正常运行不需要生成代码或编译扩展。
- 没有自动化测试目录、测试配置、lint、格式化或类型检查配置。
- `.gitignore` 只忽略 `__pycache__/`、`*.py[cod]` 和 `.vscode/`。
- `readme.md` 提到 VS Code F5 启动，但 `.vscode/` 被忽略，仓库中没有可复用的 launch/task 配置。

主要运行配置集中在 `settings.py`：

- `DUAL_SCREEN=True`：默认启用双棋盘。
- `TWO_WINDOW=True`：双棋盘启用时优先尝试双窗口。
- `DEFAULT_LANG="zh"`：默认中文界面。
- `FIXED_MAXIMIZED=True`：窗口最大化并采用固定窗口路径。
- `SWAP_SCREENS=False`：启动时是否对调红黑窗口所在屏幕。
- 同文件还定义画布、棋盘、字体以外的布局尺寸、颜色、棋子类型/名称/价值和双语操作说明。

`DEBUG` 目前只定义、未被读取；`print_function_name` 装饰器会无条件打印被装饰方法名，不受 `DEBUG` 控制。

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
- Enter：开始/暂停；对局结束后重开。
- U：悔棋。
- R：重新开始并立即进入运行状态。
- M：静音切换。
- L：中英文切换，也可点击“中/EN”按钮。
- B：双窗口模式下对调红黑窗口所在屏幕。
- D：单棋盘/双棋盘切换。
- T：双棋盘/双窗口切换；无副屏时不会启用双窗口。
- ESC：退出。

## 代码结构与职责

```text
chinese_chess/
├── ChineseChess.py       # 推荐入口；修正 sys.path，创建并运行游戏
├── game.py              # 游戏状态、事件循环、显示模式、SDL/Win32 双窗口、绘制调度
├── settings.py          # 全局常量、默认选项、棋子数据和双语文案/快捷键说明
├── decorator.py         # print_function_name 调试输出装饰器
├── components/
│   ├── board.py         # 棋盘状态、规则、合法着法、棋谱、走子/悔棋、吃子得分
│   ├── piece.py         # Piece 数据、属性和棋子绘制
│   ├── ui.py            # 字体选择、双语 UI、坐标变换、棋盘/侧边栏/棋谱绘制
│   ├── resources.py     # 按钮图片加载、缩放及加载失败时的绘制型备用图标
│   └── audio.py         # 音效/音乐、静音、木质落子音随机播放及缺文件时合成
└── res/                 # 本地 JPG/WAV/MP3 资源
```

`components/` 没有 `__init__.py`，按当前以项目根目录为导入根路径的方式工作。模块使用 `from components... import ...` 和 `from settings import *` 的绝对导入风格；修改导入时须保持直接运行入口可用。

### 核心数据流

1. `ChineseChessGame.run()` 调用 `new_game()`，随后以最高 60 FPS 泵事件。
2. 鼠标/键盘事件更新 `Board`、`UI`、`AudioManager` 或游戏状态。
3. `_state_dirty` 标记内容变化，`_scale_dirty` 标记尺寸变化；只有需要时才重画或缩放，避免空闲帧和两个窗口的持续全量复制。
4. `UI` 把固定尺寸虚拟画布渲染到窗口视口；黑方视角只做显示坐标翻转，不改变 `Board` 的逻辑坐标。
5. 双窗口时红方使用 Pygame 主窗口，黑方使用 SDL 创建的第二个窗口；单窗口时使用普通 Pygame surface。

### 棋盘与规则约定

- 棋盘为 9 列、10 行，逻辑坐标统一为 `(col, row)` 且从 0 开始。
- 黑方初始底线在 `row=0`，红方初始底线在 `row=9`；红方向行号减小方向前进。
- `Piece` 是可变对象，`Board.grid` 与走子历史共享棋子对象；走子/悔棋时必须同步 `grid` 和棋子的 `col`、`row`。
- `get_pseudo_legal_moves()` 只生成棋子规则允许的候选；`get_legal_moves()` 和 `is_legal_move()` 还通过临时走子排除自将。
- 已实现宫、象眼/不过河、马腿、炮架、兵过河、将帅照面和自将检查。
- `make_move()` 成功返回 `MoveRecord`，失败返回 `None`；记录包含起止位置、被吃棋子和中文棋谱。
- `undo()` 只撤销最后一步并恢复被吃棋子；`ChineseChessGame.undo_move()` 负责同步回合、选择状态和游戏结束状态。
- `captured_by()` 与 `material_score()` 从历史记录计算吃子和分数，将帅不计入物质分。

修改规则时，应同时检查合法性过滤、终局判断、棋谱和悔棋，不能只改候选走法。

### 显示与平台细节

`game.py` 不只是普通游戏循环，还包含底层窗口实现：

- `_SdlRuntime` 通过 `ctypes` 加载 Pygame 自带的 SDL2 动态库，并声明原生函数签名。
- `_SecondWindow` 直接操作 SDL window/surface，读取原生结构体偏移并按 pitch 复制像素。
- `DualView` 管理红/黑窗口、显示器定位、鼠标坐标、缩放、关闭事件和屏幕对调。
- Windows 使用 Win32 DPI、显示器、HWND、客户区坐标和最大化 API；其他平台使用 SDL 回退路径。
- 鼠标坐标必须经过“窗口本地坐标 → 固定画布坐标 → 棋盘逻辑坐标”转换。修改布局时同步检查 `_fit_viewport()`、`_window_to_canvas()`、`UI.pixel_to_board()` 及黑方翻转。
- 固定最大化、双屏和不同 DPI 是已有实现重点；相关改动需要真实窗口验证，导入成功不足以证明正确。

字体由 `components/ui.py` 选择：Windows 优先检查已知中文字体文件，再查系统字体；所有字体索引访问都有异常兜底。界面新增文案时应同步更新 `TEXTS` 的中英文条目；新增操作说明应更新 `settings.py` 的 `INSTRUCTIONS`，并视需要更新 `readme.md`。

### 资源与音频

- 资源目录通过 `__file__` 推导，不依赖进程当前目录。
- `ResourceManager` 当前加载 `sound_on.jpg`、`sound_off.jpg`、`play.jpg`、`pause.jpg`，失败时生成备用图标。
- `AudioManager` 当前加载 ReadyGo、Pause、DelLines、Pass、lost、GAMEOVER 音效、三种 `wood_move*.wav` 和 `ChineseChess_Guzheng_BGM.wav`。
- 普通走子随机播放木质落子音且避免连续重复；样本不可用时在系统临时目录合成 WAV。
- 音频设备或单个资源加载失败会打印错误并尽量继续运行。
- `res/BackgroundMusict_...mp3` 当前没有被运行代码引用。
- 文件名大小写和后缀应保持原样，避免在大小写敏感平台上失效。

## 代码风格与修改约定

- 注释、文档字符串和项目文档主要使用中文；新增说明沿用中文，界面用户文案保持中英双语。
- 使用 4 空格缩进，类名采用 PascalCase，函数/变量采用 snake_case，常量采用 UPPER_SNAKE_CASE。
- 保持现有小型类加模块级辅助函数的组织方式，不为简单改动引入新的框架或架构层。
- `settings.py` 是共享常量中心；现有模块普遍通配导入它。新增共享常量沿用这一模式，避免循环导入。
- `board.py` 使用 `dataclass` 和类型别名/类型标注；其他模块较动态。局部修改应匹配所在文件，不做无关的全仓风格改写。
- 资源、音频、字体和原生窗口代码包含面向实际故障的回退逻辑；修改时保留可运行回退，并让错误信息足够定位问题。
- 不把 `DEBUG` 当成现有日志开关；若要启用它，需要明确接入相关行为。
- 若新增用户可见操作，同步更新快捷键处理、`INSTRUCTIONS` 和 `readme.md`。

## 测试与验证

仓库目前没有自动化测试，也没有声明测试依赖；不要假定 `pytest` 已安装或存在标准测试命令。当前已验证的检查是：

- 上述 `compileall` 语法编译。
- `Board` 初始化 32 枚棋子、合法兵步、走子和悔棋的内联断言。
- 在 dummy 视频/音频驱动下创建 `ChineseChessGame`、开始游戏并执行一次真实渲染。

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
- UI 改动：实际启动游戏，检查点击、棋谱滚动、暂停/重开、中英文切换和窗口缩放。
- 双窗口改动：在真实双显示器环境检查 D/T/B、两侧各自只能操作本方、黑窗关闭、焦点、最大化及不同 DPI。
- 音频改动：检查首次播放、连续落子、吃子、静音恢复、暂停/继续和无音频设备启动。
- 资源改动：从项目根目录启动，并验证加载失败时的备用路径。

不要仅为让无头检查通过而删除真实窗口逻辑；无头结果和真实交互结果应分别报告。

## 部署、安全与外部边界

- 当前交付方式就是检出源码、安装 Pygame、运行入口；没有安装器、自动更新、服务进程或部署目标。
- 程序运行时不访问网络，不读取远程配置，也没有凭据处理流程。
- 输入来自本地鼠标、键盘和窗口事件；资源来自仓库 `res/`，字体来自本机，临时合成音频写入系统临时目录。
- 原生互操作是主要兼容性和安全边界：SDL 函数签名、结构体布局、指针和像素内存复制必须与目标 Pygame/SDL 构建一致。修改这些代码后必须做实际平台测试。
- 入口会修改 `sys.path`，SDL 加载会优先使用 Pygame 安装目录；排错时应确认实际运行的 Python、Pygame 和 SDL 来自预期环境。
