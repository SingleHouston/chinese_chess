chinese_chess/
│── ChineseChess.py        # 游戏入口
│── settings.py            # 游戏配置和常量
│── decorator.py           # 调试装饰器
│── components/
│   ├── piece.py           # 棋子类
│   ├── board.py           # 象棋棋盘与规则类
│   ├── ui.py              # 用户界面组件
│   ├── resources.py       # 资源管理
│   └── audio.py           # 音频管理
└── game.py                # 主游戏逻辑

运行方式：
    pip install pygame
    python D:\github_ssh\chinese_chess\ChineseChess.py

    或先进入本项目目录再运行：
    cd D:\github_ssh\chinese_chess
    python ChineseChess.py

    在 VS Code 中打开 chinese_chess 文件夹后，直接按 F5 选择 "Run Chinese Chess" 即可运行。

在 WSL (Ubuntu) 中运行时，先安装中文字体，否则文字可能显示为问号：
    sudo apt update
    sudo apt install fonts-noto-cjk

操作说明：
    鼠标左键：选择棋子 / 移动棋子
    Enter   ：开始 / 暂停
    U       ：悔棋
    R       ：重新开始
    M       ：静音切换
    L       ：中英文界面切换（也可点击侧边栏 中/EN 按钮）
    B       ：红黑视角对调（双窗口模式下交换两个窗口显示的内容，窗口本身不动）
    A       ：人机对弈 / 难度循环（关闭→初级→中级→高级，settings.py 可改执棋方与默认难度）
    D       ：单窗口 / 双棋盘切换
    T       ：双棋盘 / 双窗口（红方、黑方两个独立窗口）切换
    ESC     ：退出游戏
