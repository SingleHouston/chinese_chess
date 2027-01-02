import copy
import ctypes
import os
import sys
import threading
import time
import pygame
from pygame import mixer
if sys.platform == "win32":
    from ctypes import wintypes

from settings import *
from decorator import print_function_name
from components.board import Board
from components.ui import UI
from components.resources import ResourceManager
from components.audio import AudioManager
from components.ai import ChessAI
from components.ai_book import OpeningBook


def enable_dpi_awareness():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except (AttributeError, OSError):
                pass


def get_work_area_size():
    if sys.platform == "win32":
        try:
            class RECT(ctypes.Structure):
                _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                            ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

            rect = RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                return rect.right - rect.left, rect.bottom - rect.top
        except (AttributeError, OSError):
            pass
    info = pygame.display.Info()
    return info.current_w, info.current_h


SDL_WINDOWEVENT = 0x200
SDL_WINDOWEVENT_SIZE_CHANGED = 0x6
SDL_WINDOWEVENT_CLOSE = 0xE

# 单窗口双棋盘布局：左视图（红方）只保留棋盘区，右视图（黑方）保留完整侧边栏，
# 对局面板只显示一份，避免两份重复的操作说明
COMPACT_VIEW_W = PLAY_AREA_COL * BASE_BLOCK_SIZE
DUAL_TOTAL_W = COMPACT_VIEW_W + CANVAS_WIDTH

# SDL_EventFilter callback type (userdata, event*) -> int
SDL_EVENT_FILTER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)


def _enum_monitors_win32():
    """Win32 枚举所有显示器，返回 [(hmonitor, rcMonitor, rcWork)]（物理像素坐标）。

    主屏 = rcMonitor 原点为 (0,0) 的那块。SDL 的显示器顺序在多屏不同 DPI 时不可靠。
    """
    if sys.platform != "win32":
        return []
    out = []

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_ulong),
                    ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT),
                    ("dwFlags", ctypes.c_ulong)]

    user32 = ctypes.windll.user32
    MONITORENUMPROC = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
        ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def _cb(hmon, hdc, lprect, lparam):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            out.append((hmon, info.rcMonitor, info.rcWork))
        return True

    try:
        user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(_cb), 0)
    except Exception:
        pass
    return out


def _find_hwnd_by_title(title):
    """按完整窗口标题查找顶层窗口 HWND（用于 SDL syswm 失败时的兜底）"""
    found = []
    if sys.platform != "win32":
        return None
    user32 = ctypes.windll.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, lparam):
        buf = ctypes.create_unicode_buffer(256)
        if user32.GetWindowTextW(hwnd, buf, 256) and buf.value == title:
            found.append(hwnd)
            return False
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return found[0] if found else None


class _SdlRuntime:
    """直接调用 pygame 自带 SDL2 动态库里的函数（ctypes）。

    pygame 2.6 的 _sdl2.Window 只能包装主窗口（from_display_module 返回的还是
    同一个窗口），没有创建第二个真正独立窗口的能力；所以黑方窗口用
    SDL_CreateWindow 创建，像素直接写入 SDL_GetWindowSurface 返回的窗口表面，
    再用 SDL_UpdateWindowSurface 刷新。
    """

    SDL_WINDOW_RESIZABLE = 0x20
    SDL_WINDOW_MAXIMIZED = 0x80
    SDL_PIXELFORMAT_RGB24 = 0x17101803

    _EVENT_SIZE = 56          # sizeof(SDL_Event) = 56 字节（SDL 2.0/2.28/2.32）
    _PEEK = 2                 # SDL_PEEKEVENT
    _GET = 3                  # SDL_GETEVENT

    def __init__(self):
        self.sdl = self._open_library()
        self._proto = self._load_functions()

    @staticmethod
    def _open_library():
        base = os.path.dirname(os.path.abspath(pygame.__file__))
        candidate = os.path.join(base, "SDL2.dll")
        if os.path.exists(candidate):
            try:
                return ctypes.WinDLL(candidate)
            except OSError:
                pass
        # 其它平台/打包方式：从当前进程里找已加载的 SDL2
        for name in ("SDL2.dll", "libSDL2-2.0.so.0", "libSDL2-2.0.so", "libSDL2.dylib"):
            try:
                return ctypes.CDLL(name)
            except OSError:
                continue
        raise OSError("找不到 SDL2 动态库")

    def _load_functions(self):
        """返回 {函数名: 带正确签名的 ctypes 函数对象}"""
        sdl = self.sdl
        V = ctypes.c_void_p
        I = ctypes.c_int
        U = ctypes.c_uint32
        S = ctypes.c_char_p
        PI = ctypes.POINTER(ctypes.c_int)
        proto = {
            "SDL_CreateWindow": (V, [S, I, I, I, I, U]),
            "SDL_DestroyWindow": (None, [V]),
            "SDL_GetWindowID": (U, [V]),
            "SDL_GetWindowFromID": (V, [U]),
            "SDL_GetWindowSurface": (V, [V]),
            "SDL_UpdateWindowSurface": (I, [V]),
            "SDL_SetWindowTitle": (None, [V, S]),
            "SDL_SetWindowPosition": (None, [V, I, I]),
            "SDL_SetWindowSize": (None, [V, I, I]),
            "SDL_GetWindowSize": (None, [V, PI, PI]),
            "SDL_GetWindowPosition": (None, [V, PI, PI]),
            "SDL_ShowWindow": (None, [V]),
            "SDL_MaximizeWindow": (None, [V]),
            "SDL_SetWindowResizable": (None, [V, I]),
            "SDL_RaiseWindow": (None, [V]),
            "SDL_PumpEvents": (None, []),
            "SDL_PeepEvents": (I, [V, I, I, U, U]),
            "SDL_GetGlobalMouseState": (U, [PI, PI]),
            "SDL_GetWindowWMInfo": (I, [V, V]),
            "SDL_GetWindowDisplayIndex": (I, [V]),
            "SDL_GetDisplayUsableBounds": (I, [I, V]),
            "SDL_GetDisplayBounds": (I, [I, V]),
            "SDL_GetNumVideoDisplays": (I, []),
            "SDL_LockSurface": (I, [V]),
            "SDL_UnlockSurface": (None, [V]),
            "SDL_AddEventWatch": (I, [ctypes.c_void_p, ctypes.c_void_p]),
            "SDL_DelEventWatch": (None, [ctypes.c_void_p, ctypes.c_void_p]),
            "SDL_GetError": (S, []),
        }
        out = {}
        for name, (restype, argtypes) in proto.items():
            fn = getattr(sdl, name, None)
            if fn is None:
                continue
            fn.restype = restype
            fn.argtypes = argtypes
            out[name] = fn
        return out

    def __getattr__(self, name):
        # 只暴露已加载的函数
        proto = self.__dict__.get("_proto", {})
        if name in proto:
            return proto[name]
        raise AttributeError(name)


class _SecondWindow:
    """黑方窗口：真正的第二个 SDL 窗口，有自己的窗口表面（直接写像素）。"""

    def __init__(self, sdl, title, pos, size, maximized=False):
        self.sdl = sdl
        self.handle = None
        self.id = None
        self.window_surface = None
        self.size = size
        self.hwnd = None
        self.owns_window = True
        self.title = title
        x, y = (pos[0], pos[1]) if pos is not None else (0, 0)
        # 最大化时先按普通窗口创建（不可缩放），之后用 Win32 ShowWindow 最大化
        flags = 0 if maximized else sdl.SDL_WINDOW_RESIZABLE
        h = sdl.SDL_CreateWindow(
            title.encode("utf-8"), int(x), int(y), int(size[0]), int(size[1]),
            flags,
        )
        if not h:
            err = sdl.SDL_GetError()
            raise RuntimeError(f"SDL_CreateWindow 失败: {err!r}")
        self.handle = h
        self.id = sdl.SDL_GetWindowID(h)
        self.refresh_surface()
        sdl.SDL_ShowWindow(h)
        self.hwnd = self._get_hwnd()

    def _get_hwnd(self):
        """取窗口的 Win32 HWND（用于 ScreenToClient 鼠标换算，跨屏 DPI 才正确）"""
        if sys.platform != "win32":
            return None
        try:
            major, minor, patch = pygame.get_sdl_version()

            class _SdlVersion(ctypes.Structure):
                _fields_ = [("major", ctypes.c_uint8),
                            ("minor", ctypes.c_uint8),
                            ("patch", ctypes.c_uint8)]

            class _WinInfo(ctypes.Structure):
                _fields_ = [("version", _SdlVersion), ("subsystem", ctypes.c_int),
                            ("hwnd", ctypes.c_void_p), ("hdc", ctypes.c_void_p),
                            ("hinstance", ctypes.c_void_p)]

            info = _WinInfo()
            info.version = _SdlVersion(major, minor, patch)
            if self.sdl.SDL_GetWindowWMInfo(self.handle, ctypes.byref(info)):
                return info.hwnd
        except Exception:
            pass
        # SDL_GetWindowWMInfo 失败时按窗口标题枚举查找（黑方窗口标题唯一）
        title = getattr(self, "title", None)
        if title:
            try:
                return _find_hwnd_by_title(title)
            except Exception:
                pass
        return None

    def refresh_surface(self):
        """取窗口表面并读取尺寸（尺寸变化后必须重新获取，表面会被重建）"""
        sdl = self.sdl
        surf = sdl.SDL_GetWindowSurface(self.handle)
        if not surf:
            raise RuntimeError(f"SDL_GetWindowSurface 失败: {sdl.SDL_GetError()!r}")
        self.window_surface = surf
        w, h = ctypes.c_int(0), ctypes.c_int(0)
        sdl.SDL_GetWindowSize(self.handle, ctypes.byref(w), ctypes.byref(h))
        self.size = (w.value, h.value)
        self._pixel_order = self._detect_pixel_order(surf)
        return surf

    @staticmethod
    def _detect_pixel_order(surf_ptr):
        """根据 SDL_Surface.format 的 masks 判断 tostring 应使用的格式"""
        # SDL_PixelFormat: format(u32), palette*, BitsPerPixel(u8), BytesPerPixel(u8), padding[2],
        #                  Rmask(u32), Gmask(u32), Bmask(u32), Amask(u32), ...
        fmt_ptr = ctypes.c_void_p.from_address(surf_ptr + 8).value
        if not fmt_ptr:
            return "BGRA"
        bpp = ctypes.c_uint8.from_address(fmt_ptr + 9).value
        if bpp == 3:
            return "RGB"  # 24 位基本按 RGB 处理，后续按需扩展
        masks = []
        for off in (12, 16, 20, 24):
            masks.append(ctypes.c_uint32.from_address(fmt_ptr + off).value)
        r, g, b, a = masks
        # 小端机器：内存字节顺序与 mask 相反
        if r == 0x00FF0000 and g == 0x0000FF00 and b == 0x000000FF:
            return "BGRA"  # 内存 BGRX
        if r == 0x000000FF and g == 0x0000FF00 and b == 0x00FF0000:
            return "RGBA"  # 内存 RGBX
        if r == 0xFF000000 and g == 0x00FF0000 and b == 0x0000FF00:
            return "RGBA"  # 内存 RGBA? 极少见
        return "BGRA"  # Windows 默认兜底

    def present(self, surface, tag="?"):
        """把缩放后的 pygame.Surface 像素拷进窗口表面（窗口表面格式是 SDL RGBX8888 / ARGB8888）"""
        sdl = self.sdl
        surf_ptr = self.window_surface
        if not surf_ptr:
            surf_ptr = self.refresh_surface()

        # 锁定窗口表面（失败时刷新表面重试一次，WSLg 下偶发）
        if sdl.SDL_LockSurface(surf_ptr) != 0:
            try:
                surf_ptr = self.refresh_surface()
            except Exception:
                if DEBUG:
                    print(f"[present {tag}] SKIP: refresh_surface failed")
                return
            if sdl.SDL_LockSurface(surf_ptr) != 0:
                if DEBUG:
                    print(f"[present {tag}] SKIP: lock failed {sdl.SDL_GetError()!r}")
                return
        try:
            surf_addr = surf_ptr
            sw = ctypes.c_int.from_address(surf_addr + 16).value
            sh = ctypes.c_int.from_address(surf_addr + 20).value
            pitch = ctypes.c_int.from_address(surf_addr + 24).value
            pixels = ctypes.c_void_p.from_address(surf_addr + 32).value
            if not pixels or sw <= 0 or sh <= 0:
                if DEBUG:
                    print(f"[present {tag}] SKIP: no pixels surf=({sw}x{sh})")
                return
            self.size = (sw, sh)

            src_w, src_h = surface.get_size()
            if (sw, sh) != (src_w, src_h):
                # 表面尺寸与缓冲不一致（WSLg 缩放/重建后常见）：
                # 不再跳过（跳过会导致窗口永远停在旧帧），现场缩放到表面尺寸再写
                tmp = pygame.Surface((sw, sh)).convert()
                pygame.transform.smoothscale(surface, (sw, sh), tmp)
                surface = tmp
                src_w, src_h = sw, sh

            # SDL 窗口表面格式为 RGBX8888；pygame Surface 是 RGB，用 BGRA 输出可让内存字节顺序对齐
            tobytes = getattr(pygame.image, "tobytes", None)
            raw = (tobytes or pygame.image.tostring)(surface, self._pixel_order)
            row_bytes = sw * 4
            dest = pixels
            mem = ctypes.memmove
            if row_bytes == pitch:
                mem(dest, raw, row_bytes * sh)
            else:
                for row in range(sh):
                    mem(dest + row * pitch, raw[row * row_bytes:(row + 1) * row_bytes], row_bytes)
        finally:
            sdl.SDL_UnlockSurface(surf_ptr)
        if sdl.SDL_UpdateWindowSurface(self.handle) != 0:
            if not getattr(self, "_update_warned", False):
                self._update_warned = True
                print(f"窗口刷新失败: {sdl.SDL_GetError()!r}")
        elif DEBUG:
            print(f"[present {tag}] ok surf=({sw}x{sh}) src=({src_w}x{src_h})")

    @classmethod
    def attach(cls, sdl, handle):
        """包装一个已存在的 SDL 窗口（如 pygame 主窗口），不拥有它的生命周期"""
        obj = cls.__new__(cls)
        obj.sdl = sdl
        obj.handle = handle
        obj.id = sdl.SDL_GetWindowID(handle)
        obj.window_surface = None
        obj.size = (0, 0)
        obj.hwnd = obj._get_hwnd()
        obj.owns_window = False
        obj.refresh_surface()
        return obj

    def close(self):
        if self.handle and getattr(self, "owns_window", True):
            try:
                self.sdl.SDL_DestroyWindow(self.handle)
            except Exception:
                pass
        self.handle = None

    def wm_info(self):
        """返回 (hinstance, hwnd)，用于把焦点还给主窗口"""
        if not self.handle:
            return None, None
        try:
            class _WMInfoWindows(ctypes.Structure):
                _fields_ = [("version", ctypes.c_int), ("system", ctypes.c_int),
                            ("hwnd", ctypes.c_void_p), ("hdc", ctypes.c_void_p),
                            ("hinstance", ctypes.c_void_p)]
            info = _WMInfoWindows()
            info.version = 1  # SDL_SYSWM_VERSION
            info.system = 0
            if self.sdl.SDL_GetWindowWMInfo(self.handle, ctypes.byref(info)):
                return info.hinstance, info.hwnd
        except Exception:
            pass
        return None, None


class DualView:
    """两个独立窗口（红方窗口 / 黑方窗口），可分别拖到各自屏幕。

    - 红方窗口：pygame 主显示窗口（pygame.display.set_mode），正常 blit + flip
    - 黑方窗口：用 SDL_CreateWindow 新建的第二个窗口，有自己的窗口表面，直接写像素
    - 两个窗口各自独立地响应鼠标 / 缩放 / 关闭
    - 鼠标坐标：统一用「SDL 全局鼠标坐标 - 窗口客户区原点」，两个窗口都适用
    """

    CAPTION_SUFFIX = {
        RED_SIDE: "红方视角 RED",
        BLACK_SIDE: "黑方视角 BLACK",
    }

    def __init__(self, rects, base_caption):
        self.windows = {}
        self.failed = False
        self._tmp = {}
        self._red_id = None
        self._red_sdl = None
        self._red_view = None
        self._black = None
        self._flip_needed = False
        self.sdl = _SdlRuntime()

        # 目标显示器：红方=主屏（虚拟屏原点 (0,0) 所在的显示器），黑方=另一块屏。
        # Windows 下用 Win32 物理坐标定位（SDL 坐标在多屏不同 DPI 时不可靠）
        self._target_display = {RED_SIDE: 0, BLACK_SIDE: 1}
        self._target_work = {}
        self._target_hmon = {}
        try:
            monitors = _enum_monitors_win32()
            if monitors:
                primary = [m for m in monitors if m[1].left == 0 and m[1].top == 0] or monitors[:1]
                others = [m for m in monitors if m not in primary]
                for side, mon in ((RED_SIDE, primary[0]), (BLACK_SIDE, (others or primary)[0])):
                    hmon, _, work = mon
                    self._target_hmon[side] = hmon
                    self._target_work[side] = (
                        work.left, work.top, work.right - work.left, work.bottom - work.top)
                self._target_display = {RED_SIDE: 0, BLACK_SIDE: len(others) if others else 0}
            else:
                count = max(1, self.sdl.SDL_GetNumVideoDisplays())
                primary = self._primary_display_index(count)
                other = next((i for i in range(count) if i != primary), primary)
                self._target_display = {RED_SIDE: primary, BLACK_SIDE: other}
                for side, idx in self._target_display.items():
                    work = self._work_area_for_display(idx)
                    if work is not None:
                        self._target_work[side] = work
        except Exception:
            pass
        if SWAP_SCREENS:
            # 默认屏幕对调（接线/枚举顺序与预期相反时用）
            self._target_work = {RED_SIDE: self._target_work.get(BLACK_SIDE),
                                 BLACK_SIDE: self._target_work.get(RED_SIDE)}
            self._target_hmon = {RED_SIDE: self._target_hmon.get(BLACK_SIDE),
                                 BLACK_SIDE: self._target_hmon.get(RED_SIDE)}
            self._target_display = {RED_SIDE: self._target_display.get(BLACK_SIDE),
                                    BLACK_SIDE: self._target_display.get(RED_SIDE)}

        red_rect = rects[RED_SIDE]
        flags = 0 if FIXED_MAXIMIZED else pygame.RESIZABLE
        self._base_caption = base_caption
        self.content_swapped = False  # 内容对调：主窗口显示黑方视角、副窗口显示红方视角
        if FIXED_MAXIMIZED and RED_SIDE in self._target_work:
            # 红方固定在主屏：直接按其工作区尺寸创建窗口，
            # pygame 显示表面一步到位，之后走红方快速渲染路径（blit+flip）
            x, y, w, h = self._target_work[RED_SIDE]
            red_rect = pygame.Rect(x, y, w, h)
        self.screen = pygame.display.set_mode((red_rect.w, red_rect.h), flags)
        pygame.display.set_caption(f"{base_caption} - {self.CAPTION_SUFFIX[RED_SIDE]}")
        self.windows[RED_SIDE] = {
            "surface": self.screen,
            "size": (red_rect.w, red_rect.h),
        }

        # 主窗口在 SDL 里通常是 id=1（pygame 先创建的窗口）；HWND 不能当 SDL id 用
        for candidate in range(1, 8):
            handle = self.sdl.SDL_GetWindowFromID(candidate)
            if handle:
                self._red_id = candidate
                self._red_sdl = handle
                break
        try:
            self.sdl.SDL_SetWindowPosition(self._red_sdl, int(red_rect.x), int(red_rect.y))
        except Exception:
            pass
        try:
            # 红方主窗口也走 SDL 窗口表面渲染（与黑方同一路径），
            # 这样最大化/跨屏时 pygame 显示表面尺寸不一致的问题都不存在
            self._red_view = _SecondWindow.attach(self.sdl, self._red_sdl)
        except Exception as exc:
            print(f"主窗口表面接管失败: {exc}")
            self._red_view = None
        if FIXED_MAXIMIZED:
            self._maximize_side(RED_SIDE)

        black_rect = rects[BLACK_SIDE]
        if FIXED_MAXIMIZED and BLACK_SIDE in self._target_work:
            # 黑方固定在副屏：直接按其工作区尺寸创建（位置在 _maximize_side 里强制校正）
            x, y, w, h = self._target_work[BLACK_SIDE]
            black_rect = pygame.Rect(x, y, w, h)
        title = f"{base_caption} - {self.CAPTION_SUFFIX[BLACK_SIDE]}"
        try:
            self._black = _SecondWindow(
                self.sdl, title, (black_rect.x, black_rect.y), (black_rect.w, black_rect.h),
                maximized=FIXED_MAXIMIZED,
            )
            if FIXED_MAXIMIZED:
                self._maximize_side(BLACK_SIDE)
            self.windows[BLACK_SIDE] = {
                "surface": None,
                "size": self._black.size,
            }
            self._black_events = []
            self._watch_callback = self._make_event_watch()
            self.sdl.SDL_AddEventWatch(
                ctypes.cast(self._watch_callback, ctypes.c_void_p), None
            )
        except Exception as exc:
            print(f"创建第二个窗口失败，退化为单窗口双棋盘: {exc}")
            self.failed = True
            self._black = None

        if not self.failed:
            self._auto_assign_views()
            self._apply_captions()

    # ---------- 视角分配（窗口不动，内容可对调）----------
    def view_side_of(self, window_side):
        """某个窗口当前显示哪一方的视角"""
        if not self.content_swapped:
            return window_side
        return BLACK_SIDE if window_side == RED_SIDE else RED_SIDE

    def toggle_content_swap(self):
        """B 键：手动对调两个窗口显示的红黑视角（窗口不动，只换内容）。

        WSL/Wayland 下无法可靠检测窗口所在屏幕，启动时会尽量自动分配，
        若显示反了按一下 B 即可纠正。
        """
        self.content_swapped = not self.content_swapped
        self._apply_captions()
        return self.content_swapped

    def _apply_captions(self):
        """按当前视角分配刷新两个窗口的标题"""
        try:
            pygame.display.set_caption(
                f"{self._base_caption} - {self.CAPTION_SUFFIX[self.view_side_of(RED_SIDE)]}")
        except Exception:
            pass
        if self._black is not None:
            try:
                self.sdl.SDL_SetWindowTitle(
                    self._black.handle,
                    f"{self._base_caption} - {self.CAPTION_SUFFIX[self.view_side_of(BLACK_SIDE)]}".encode("utf-8"))
            except Exception:
                pass

    def _auto_assign_views(self):
        """按窗口实际所在屏幕分配视角，尽量保证「主屏窗口显示红方」。

        Windows 原生：用 SDL 显示器编号检测，可信。
        WSLg/Wayland：合成器接管窗口摆放，SDL 上报的位置不可信（实测会
        把叠在主屏的黑方窗口报成在副屏），此时按"后创建的黑方窗口在主屏"
        的启发式直接对调内容；显示反了按 B 手动切换。
        """
        if sys.platform != "win32":
            self.content_swapped = True
            self._apply_captions()
            if DEBUG:
                print("[dualview] non-Windows (WSL/Wayland): "
                      "compositor owns placement, default content_swapped=True")
            return

        swapped = None
        red_idx = black_idx = primary_idx = -1
        try:
            rect = (ctypes.c_int * 4)()
            count = max(1, self.sdl.SDL_GetNumVideoDisplays())
            primary_idx = 0
            for idx in range(count):
                if self.sdl.SDL_GetDisplayBounds(idx, rect) == 0 \
                        and rect[0] == 0 and rect[1] == 0:
                    primary_idx = idx
                    break

            if self._red_view is not None and self._black is not None:
                red_idx = self.sdl.SDL_GetWindowDisplayIndex(self._red_view.handle)
                black_idx = self.sdl.SDL_GetWindowDisplayIndex(self._black.handle)
                if red_idx >= 0 and black_idx >= 0 and red_idx != black_idx:
                    swapped = (black_idx == primary_idx)
        except Exception:
            pass

        if DEBUG:
            print(f"[dualview] displays={count} primary={primary_idx} "
                  f"red_on={red_idx} black_on={black_idx} swapped={self.content_swapped}->{swapped}")
        if swapped is not None:
            self.content_swapped = swapped
            self._apply_captions()

    def _make_event_watch(self):
        """创建 SDL 事件监视回调，捕获黑方窗口的缩放 / 关闭事件。"""
        black_id = self._black.id
        events = self._black_events

        @SDL_EVENT_FILTER
        def callback(userdata, event_ptr):
            etype = ctypes.c_uint32.from_address(event_ptr).value
            if etype != SDL_WINDOWEVENT:
                return 1
            wid = ctypes.c_uint32.from_address(event_ptr + 8).value
            if wid != black_id:
                return 1
            event = ctypes.c_uint8.from_address(event_ptr + 12).value
            d1 = ctypes.c_int32.from_address(event_ptr + 16).value
            d2 = ctypes.c_int32.from_address(event_ptr + 20).value
            events.append((event, d1, d2))
            return 1

        return callback

    # ---------- 窗口信息 ----------
    def side_of_window(self, window_id):
        """pygame 事件的 event.window 对应哪一侧；无法识别时返回 None"""
        if window_id is None:
            return None
        if window_id == self._red_id:
            return RED_SIDE
        if self._black is not None and window_id == self._black.id:
            return BLACK_SIDE
        return None

    def _hwnd(self, side):
        """某侧窗口的 Win32 HWND（没有时返回 None）"""
        if sys.platform != "win32":
            return None
        if side == RED_SIDE:
            try:
                return pygame.display.get_wm_info().get("window")
            except Exception:
                return None
        return getattr(self._black, "hwnd", None)

    def side_of_mouse(self):
        """鼠标当前落在哪个窗口上：返回 RED_SIDE / BLACK_SIDE / None"""
        if sys.platform == "win32":
            try:
                pt = wintypes.POINT()
                ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                hwnd = ctypes.windll.user32.WindowFromPoint(pt)
                if hwnd:
                    root = ctypes.windll.user32.GetAncestor(hwnd, 2)  # GA_ROOT
                    for side in (RED_SIDE, BLACK_SIDE):
                        h = self._hwnd(side)
                        if h and (hwnd == h or root == h):
                            return side
                return None
            except Exception:
                return None
        # 非 Windows：回退到 SDL 全局坐标判断
        mx, my = self.global_mouse()
        for side in (RED_SIDE, BLACK_SIDE):
            origin = self.window_origin(side)
            if origin is None:
                continue
            w, h = self.size(side)
            if origin[0] <= mx < origin[0] + w and origin[1] <= my < origin[1] + h:
                return side
        return None

    def global_mouse(self):
        mx, my = ctypes.c_int(0), ctypes.c_int(0)
        self.sdl.SDL_GetGlobalMouseState(ctypes.byref(mx), ctypes.byref(my))
        return mx.value, my.value

    def mouse_pos(self, side):
        """鼠标在某窗口内的本地坐标 (x, y)；不在该窗口内返回 None"""
        if sys.platform == "win32":
            # ScreenToClient 由 Windows 直接换算客户区坐标，
            # 跨屏（不同 DPI 缩放）也准确，不再依赖估算的标题栏高度
            hwnd = self._hwnd(side)
            if hwnd:
                try:
                    pt = wintypes.POINT()
                    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                    ctypes.windll.user32.ScreenToClient(ctypes.wintypes.HWND(hwnd), ctypes.byref(pt))
                    w, h = self.size(side)
                    if 0 <= pt.x < w and 0 <= pt.y < h:
                        return (pt.x, pt.y)
                except Exception:
                    pass
            return None
        if self.side_of_mouse() != side:
            return None
        mx, my = self.global_mouse()
        ox, oy = self.window_origin(side)
        return (mx - ox, my - oy)

    def window_origin(self, side):
        """窗口客户区左上角在桌面上的坐标"""
        if sys.platform == "win32":
            hwnd = self._hwnd(side)
            if hwnd:
                try:
                    pt = wintypes.POINT(0, 0)
                    ctypes.windll.user32.ClientToScreen(ctypes.wintypes.HWND(hwnd), ctypes.byref(pt))
                    return (pt.x, pt.y)
                except Exception:
                    pass
        handle = self._red_sdl if side == RED_SIDE else (
            self._black.handle if self._black is not None else None)
        if not handle:
            return None
        x, y = ctypes.c_int(0), ctypes.c_int(0)
        self.sdl.SDL_GetWindowPosition(handle, ctypes.byref(x), ctypes.byref(y))
        return (x.value, y.value)

    def focus_red(self):
        """把输入焦点还给红方主窗口"""
        if sys.platform != "win32" or not self._red_id:
            return
        try:
            ctypes.windll.user32.SetForegroundWindow(wintypes.HWND(self._red_id))
        except Exception:
            pass

    def _maximize_side(self, side):
        """把窗口强制放到目标显示器的工作区并标记最大化；校验所在屏，不对就重试"""
        view = self._red_view if side == RED_SIDE else self._black
        if view is None:
            return
        try:
            work = self._target_work.get(side)
            target_hmon = self._target_hmon.get(side)
            target_idx = self._target_display.get(side)
            use_win32 = sys.platform == "win32" and view.hwnd
            for _ in range(3):
                if work is not None:
                    x, y, w, h = work
                    if use_win32:
                        # Win32 物理坐标定位，多屏不同 DPI 也准确。
                        # 注意：混合 DPI 多屏下 ShowWindow(SW_MAXIMIZE) 会把
                        # 副屏窗口甩到屏幕外（Windows 虚拟化缺陷），
                        # 所以这里只用 SetWindowPos 贴满工作区实现最大化效果。
                        ctypes.windll.user32.SetWindowPos(
                            wintypes.HWND(view.hwnd), None, x, y, w, h, 0x0040)
                    else:
                        self.sdl.SDL_SetWindowPosition(view.handle, x, y)
                        self.sdl.SDL_SetWindowSize(view.handle, w, h)
                elif use_win32:
                    try:
                        ctypes.windll.user32.ShowWindow(wintypes.HWND(view.hwnd), 3)
                    except Exception:
                        pass
                else:
                    self.sdl.SDL_MaximizeWindow(view.handle)
                for _ in range(4):
                    pygame.event.pump()
                    pygame.time.delay(25)
                view.refresh_surface()
                if target_hmon is not None:
                    if ctypes.windll.user32.MonitorFromWindow(
                            wintypes.HWND(view.hwnd), 0) == target_hmon:
                        break
                elif target_idx is not None:
                    try:
                        if self.sdl.SDL_GetWindowDisplayIndex(view.handle) == target_idx:
                            break
                    except Exception:
                        break
                else:
                    break
        except Exception as exc:
            print(f"{side} 窗口最大化失败: {exc}")

    def _display_usable_bounds(self, handle):
        """窗口所在显示器的可用区域 (x, y, w, h)，多屏各自独立"""
        try:
            idx = self.sdl.SDL_GetWindowDisplayIndex(handle)
            rect = (ctypes.c_int * 4)()
            if self.sdl.SDL_GetDisplayUsableBounds(idx, rect) == 0:
                return (rect[0], rect[1], rect[2], rect[3])
            if self.sdl.SDL_GetDisplayBounds(idx, rect) == 0:
                return (rect[0], rect[1], rect[2], rect[3])
        except Exception:
            pass
        return None

    def _primary_display_index(self, count):
        """主屏 = 虚拟屏原点 (0,0) 所在的显示器（SDL 顺序不一定可靠）"""
        rect = (ctypes.c_int * 4)()
        for idx in range(count):
            if self.sdl.SDL_GetDisplayBounds(idx, rect) == 0 and rect[0] == 0 and rect[1] == 0:
                return idx
        return 0

    def _work_area_for_display(self, index):
        """第 index 块显示器的可用区域 (x, y, w, h)；越界时回退到主屏"""
        try:
            rect = (ctypes.c_int * 4)()
            count = max(1, self.sdl.SDL_GetNumVideoDisplays())
            idx = index if 0 <= index < count else 0
            if self.sdl.SDL_GetDisplayUsableBounds(idx, rect) != 0:
                if self.sdl.SDL_GetDisplayBounds(idx, rect) != 0:
                    return None
            return (rect[0], rect[1], rect[2], rect[3])
        except Exception:
            return None

    def size(self, side):
        if side == RED_SIDE and self._red_view is not None:
            return self._red_view.size
        if side == RED_SIDE:
            surf = pygame.display.get_surface()
            if surf is not None:
                return surf.get_size()
            return self.windows[RED_SIDE]["size"]
        if side == BLACK_SIDE and self._black is not None:
            return self._black.size
        return self.windows[side]["size"]

    def resize(self, side, width, height):
        """响应某个窗口被缩放：重新取窗口表面 / 更新尺寸"""
        if side == RED_SIDE:
            if self._red_view is not None:
                try:
                    self._red_view.refresh_surface()
                except Exception:
                    pass
            self.windows[RED_SIDE]["size"] = self.size(RED_SIDE)
            self.windows[RED_SIDE]["surface"] = pygame.display.get_surface()
            return
        if self._black is None:
            return
        try:
            self._black.refresh_surface()
            self.windows[BLACK_SIDE]["size"] = self._black.size
        except Exception as exc:
            print(f"黑方窗口尺寸更新失败: {exc}")

    # ---------- 绘制 ----------
    def present(self, side, canvas, canvas_viewport):
        """把某视角的渲染画布（CANVAS_WIDTH x CANVAS_HEIGHT）输出到对应窗口"""
        data = self.windows[side]
        view = self._red_view if side == RED_SIDE else self._black
        if view is not None:
            # 每次绘制前同步窗口的真实表面尺寸：
            # 最大化/拖动缩放后的第一帧里旧尺寸缓冲写新 pitch 的像素会错位重影
            try:
                view.refresh_surface()
            except Exception:
                pass
            data["size"] = view.size
        win_w, win_h = self.size(side)
        # 保持画布宽高比、居中铺满当前窗口
        if canvas_viewport is not None and canvas_viewport.width > 0 and canvas_viewport.height > 0:
            ratio_w, ratio_h = canvas_viewport.width, canvas_viewport.height
        else:
            ratio_w, ratio_h = CANVAS_WIDTH, CANVAS_HEIGHT
        if win_w * ratio_h <= win_h * ratio_w:
            vw, vh = win_w, max(1, round(win_w * ratio_h / ratio_w))
        else:
            vh, vw = win_h, max(1, round(win_h * ratio_w / ratio_h))
        vp = pygame.Rect((win_w - vw) // 2, (win_h - vh) // 2, vw, vh)

        key = ("scaled", vw, vh)
        scaled = self._tmp.get(key)
        if scaled is None:
            scaled = pygame.Surface((vw, vh)).convert()
            self._tmp[key] = scaled
        pygame.transform.smoothscale(canvas, (vw, vh), scaled)

        if side == RED_SIDE:
            # 红方优先走 pygame 显示表面 + flip（快速路径，无需整帧像素拷贝）；
            # 显示表面尺寸对不上时（窗口被外部改大小）回退到 SDL 表面路径
            target = pygame.display.get_surface()
            if target is not None and target.get_size() == (win_w, win_h):
                target.fill(BLACK)
                target.blit(scaled, vp.topleft)
                self._flip_needed = True
                if DEBUG:
                    print(f"[present red] ok (fast blit {win_w}x{win_h})")
                return
            if view is None:
                if DEBUG:
                    print(f"[present red] SKIP: display surface {target.get_size() if target else None}"
                          f" != ({win_w},{win_h})")
                return  # 显示表面尺寸不对且没有 SDL 接管，跳过本帧等尺寸事件同步

        out = self._tmp.get(("out", win_w, win_h))
        if out is None:
            out = pygame.Surface((win_w, win_h)).convert()
            self._tmp[("out", win_w, win_h)] = out
        out.fill(BLACK)
        out.blit(scaled, vp.topleft)
        view.present(out, tag=side)

    def present_red_done(self):
        """红方走快速路径（blit 到显示表面）时需要 flip 才会上屏"""
        if self._flip_needed:
            self._flip_needed = False
            pygame.display.flip()

    # ---------- 黑方窗口事件 ----------
    def poll_black_events(self):
        """取走已捕获的黑方窗口事件，并汇报缩放 / 关闭。

        返回 [("resize", (w, h)) | ("close", None), ...]
        """
        if self._black is None or not self._black_events:
            return []
        out = []
        # 复制并清空，避免回调持续写入
        captured = self._black_events[:]
        self._black_events[:] = []
        for event, d1, d2 in captured:
            if event in (SDL_WINDOWEVENT_SIZE_CHANGED, 5):  # SIZE_CHANGED / RESIZED
                try:
                    self._black.refresh_surface()
                except Exception:
                    pass
                out.append(("resize", self._black.size))
            elif event == SDL_WINDOWEVENT_CLOSE:
                out.append(("close", None))
        return out

    def close(self):
        if getattr(self, "_watch_callback", None) is not None:
            try:
                self.sdl.SDL_DelEventWatch(
                    ctypes.cast(self._watch_callback, ctypes.c_void_p), None
                )
            except Exception:
                pass
            self._watch_callback = None
        if self._black is not None:
            try:
                self._black.close()
            except Exception:
                pass
            self._black = None
        if self._red_view is not None:
            try:
                self._red_view.close()  # attach 来的窗口不会被销毁
            except Exception:
                pass
            self._red_view = None


class ChineseChessGame:
    @print_function_name
    def __init__(self):
        enable_dpi_awareness()
        # 人机对弈界面用单窗口单棋盘；双人对弈才用双棋盘/双窗口
        self.dual_mode = DUAL_SCREEN and ROBOT_SIDE is None
        self.two_window = TWO_WINDOW and self.dual_mode
        if self.dual_mode:
            os.environ.setdefault("SDL_VIDEO_WINDOW_POS", "0,0")
        else:
            os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
        # 音频缓冲开大些：双窗口逐帧渲染比较吃 CPU，默认 512 采样缓冲
        # 容易欠载出现"嚓嚓"杂音；4096 约 93ms，游戏音效延迟可接受
        try:
            mixer.pre_init(44100, -16, 2, 4096)
        except Exception:
            pass
        pygame.init()
        try:
            if not mixer.get_init():
                mixer.init()
        except Exception:
            try:
                mixer.init()  # 设备拒绝大缓冲时退回默认参数
            except Exception as exc:
                print(f"音频初始化失败: {exc}")

        # 屏幕数量检测：双屏 -> 人人对弈双窗口（红方主屏、黑方副屏）；
        # 单屏 -> 人机对弈，按人机模式启动单窗口单棋盘
        self._display_count = self._detect_display_count()
        self._start_robot_side = None if self._display_count >= 2 else ROBOT_SIDE
        self.dual_mode = DUAL_SCREEN and self._start_robot_side is None
        self.two_window = (TWO_WINDOW and self.dual_mode
                           and self._display_count >= 2)

        # 脏标记：只在状态/尺寸变化时重绘，空闲帧不干活
        # （否则窗口放大后每帧全量重绘两个视角+整帧像素拷贝，拖窗口和最大化都卡）
        self._state_dirty = True   # 棋盘/界面状态变了，需要重画内容
        self._scale_dirty = True   # 窗口尺寸变了，需要重新缩放输出
        self._view_canvases = None  # 双窗口模式下缓存红/黑两张视角画布

        self.dual_view = None
        self.init_display()

        self.board = Board()
        self.ui = UI(CANVAS_WIDTH, CANVAS_HEIGHT, BASE_BLOCK_SIZE)
        self.resources = ResourceManager(BASE_BLOCK_SIZE)
        self.audio = AudioManager()

        self.running = True
        self.current_turn = RED_SIDE
        self.selected_piece = None
        self.legal_moves = []
        self.text = "GAME BEGIN"
        self.is_paused = True
        self.undo_used = 0        # 本局已用悔棋次数（上限 UNDO_LIMIT，仅人人对弈）
        self.game_over = False
        self.winner = None
        self.end_reason = ""

        # 机器人对弈：robot_side=None 关闭；'red'/'black' 表示 AI 执哪方
        self.robot_side = self._start_robot_side
        self._undo_visible = self.robot_side is None
        self.robot_level = ROBOT_DIFFICULTY
        # 初级提示开关：人机·初级默认开，其他模式默认关（C 键或"示"按钮切换）
        self.hints_on = self.robot_side is not None and self.robot_level == "easy"
        self._robot_home_side = ROBOT_SIDE if ROBOT_SIDE in (RED_SIDE, BLACK_SIDE) else BLACK_SIDE
        self.ai = ChessAI(level=self.robot_level)
        self._robot_pending = False   # 是否轮到机器人且等待其思考
        self._robot_since = 0.0       # 开始等待的时间点（让玩家先看到自己刚走的那步）
        self._robot_thinking = False  # 后台线程正在思考
        self._robot_think_start = 0.0 # 本次思考开始时间（看门狗用）
        self._robot_result = None     # 后台线程的思考结果 (from_pos, to_pos)
        self._robot_gen = 0           # 思考任务代数：局面变化后旧结果作废
        self._robot_retries = 0       # 思考异常时的重试计数（防止软锁）
        # 开局棋谱库：从实战中学习（记录机器人开局走法与胜负，下局按胜率选棋）
        self.book = OpeningBook(os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "res", "ai_book.json"))
        self._book_trace = []         # 本局机器人开局走法 [(board_key, move_key)]
        # WSLg/Wayland 会丢弃零星提交的单帧：关键操作后连续强刷若干帧
        self._repaint_boost = 0

    @staticmethod
    def _detect_display_count():
        """检测显示器数量（用于决定双窗口还是单屏双棋盘）"""
        try:
            sizes = pygame.display.get_desktop_sizes()
            if sizes:
                return len(sizes)
        except Exception:
            pass
        try:
            sdl = _SdlRuntime()
            n = sdl.SDL_GetNumVideoDisplays()
            if n:
                return n
        except Exception:
            pass
        return 1

    def _display_layout(self):
        """返回每块屏幕的几何信息 [(x, y, w, h)]，用于窗口定位"""
        try:
            displays = pygame.display.get_desktop_sizes()
        except Exception:
            displays = []
        if not displays:
            info = pygame.display.Info()
            displays = [(info.current_w, info.current_h)]
        layout = []
        offset_x = 0
        for dw, dh in displays:
            layout.append((offset_x, 0, dw, dh))
            offset_x += dw
        return layout

    def _window_rect_for(self, index, side, count):
        """计算第 index 个屏幕上的窗口大小与位置"""
        layout = self._display_layout()
        screen_count = len(layout)
        if screen_count > 1:
            disp_x, disp_y, disp_w, disp_h = layout[index % screen_count]
        else:
            disp_x, disp_y, disp_w, disp_h = layout[0]
        is_split = self.dual_mode and not self.two_window
        if is_split:
            avail_w = disp_w
        elif self.dual_mode and self.two_window and screen_count <= 1:
            avail_w = disp_w // 2
        else:
            avail_w = disp_w
        scale = min(
            1.0,
            (avail_w - 40) / CANVAS_WIDTH,
            (disp_h - 100) / CANVAS_HEIGHT,
        )
        win_w = max(MIN_WINDOW_WIDTH, int(CANVAS_WIDTH * scale))
        win_h = max(MIN_WINDOW_HEIGHT, int(CANVAS_HEIGHT * scale))
        if screen_count > 1:
            x = disp_x + (disp_w - win_w) // 2
            y = disp_y + max(0, (disp_h - win_h) // 2 - 30)
        elif self.dual_mode:
            half = disp_w // 2
            x = (half - win_w) // 2 + (half if side == BLACK_SIDE else 0)
            y = max(0, (disp_h - win_h) // 2 - 30)
        else:
            x = (disp_w - win_w) // 2
            y = max(0, (disp_h - win_h) // 2 - 30)
        return pygame.Rect(x, y, win_w, win_h)

    def init_display(self):
        """初始化显示：单窗口单棋盘 / 单窗口双棋盘 / 两个独立窗口"""
        caption = "Chinese Chess" if os.environ.get("WSL_DISTRO_NAME") else "中国象棋 (Chinese Chess)"
        self._teardown_windows()
        if getattr(self, "clock", None) is None:
            self.clock = pygame.time.Clock()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((1, 1))
        self.canvas = pygame.Surface((CANVAS_WIDTH, CANVAS_HEIGHT)).convert()

        if self.dual_mode and self.two_window:
            rects = {
                RED_SIDE: self._window_rect_for(0, RED_SIDE, 2),
                BLACK_SIDE: self._window_rect_for(1, BLACK_SIDE, 2),
            }
            self.dual_view = DualView(rects, caption)
            if self.dual_view.failed:
                self.dual_view = None
                self.two_window = False
                self.init_display()
                return
            self.screen = pygame.display.get_surface()
            self.dual_canvas = None
            self.scaled_canvas = None
            self._view_canvases = {
                RED_SIDE: pygame.Surface((CANVAS_WIDTH, CANVAS_HEIGHT)).convert(),
                BLACK_SIDE: pygame.Surface((CANVAS_WIDTH, CANVAS_HEIGHT)).convert(),
            }
            self._state_dirty = True
            self._scale_dirty = True
            self._update_viewports()
            return

        self.dual_view = None
        self._view_canvases = None
        rect = self._window_rect_for(0, RED_SIDE, 1)
        win_w, win_h = rect.w, rect.h
        layout = self._display_layout()
        if self.dual_mode and not self.two_window and len(layout) > 1:
            win_w = layout[0][2] + layout[1][2]
            win_h = max(layout[0][3], layout[1][3])
        if not self.dual_mode and GOLDEN_WINDOW:
            # 黄金分割窗口：尺寸 = 屏幕短边/φ（保持画布宽高比），居中
            gw, gh, gx, gy = self._golden_window_rect()
            self.screen = pygame.display.set_mode((gw, gh), pygame.RESIZABLE)
            pygame.display.set_caption(caption)
            try:
                pygame.display.set_window_position(gx, gy)
            except Exception:
                pass  # WSLg/Wayland 下定位无效，合成器默认居中
        else:
            flags = 0 if FIXED_MAXIMIZED else pygame.RESIZABLE
            self.screen = pygame.display.set_mode((win_w, win_h), flags)
            pygame.display.set_caption(caption)
            if FIXED_MAXIMIZED:
                self._maximize_main_window()
        self.dual_canvas = None
        if self.dual_mode:
            self.dual_canvas = pygame.Surface((DUAL_TOTAL_W, CANVAS_HEIGHT)).convert()
        self._state_dirty = True
        self._scale_dirty = True
        self._update_viewports()

    def _golden_window_rect(self):
        """返回 (w, h, x, y)：窗口尺寸为屏幕的黄金分割比例（1/φ ≈ 61.8%），
        保持画布宽高比；WINDOW_TOP 时停靠屏幕最上方，否则整体居中"""
        phi = 1.618033988749895
        try:
            sizes = pygame.display.get_desktop_sizes()
        except Exception:
            sizes = []
        dw, dh = sizes[0] if sizes else (1920, 1080)
        h = int(dh / phi)
        w = int(h * CANVAS_WIDTH / CANVAS_HEIGHT)
        max_w = int(dw / phi)
        if w > max_w:
            w = max_w
            h = int(w * CANVAS_HEIGHT / CANVAS_WIDTH)
        x = (dw - w) // 2
        y = 0 if WINDOW_TOP else (dh - h) // 2
        return w, h, x, y

    def _poll_window_size(self):
        """轮询窗口实际尺寸：WSLg/Wayland 下合成器可能异步调整窗口，
        最大化生效时机晚于首帧渲染，靠事件不可靠，这里每帧对齐视口。"""
        if self.dual_view is not None:
            return  # 双窗口各自在 present 里同步尺寸
        try:
            size = pygame.display.get_surface().get_size()
        except Exception:
            return
        if size != getattr(self, "_last_win_size", None):
            self._last_win_size = size
            self.screen = pygame.display.get_surface()
            self._update_viewports()
            self._scale_dirty = True

    def _maximize_main_window(self):
        """把 pygame 主窗口贴满主屏工作区（最大化效果，但保留标题栏的最小化/关闭按钮）。

        注意必须用 Win32 SetWindowPos 定位整个窗口（标题栏落在工作区内）；
        不能用 SDL_SetWindowPosition——它定位的是客户区，会把标题栏顶出屏幕。
        也不预先 set_mode 到工作区大小，避免窗口变成无标题栏的伪全屏。
        """
        if sys.platform == "win32":
            try:
                x, y, w, h = self._primary_display_work_area()
                # 先按工作区重建显示表面（SDL 固定尺寸窗口不接受外部放大）
                self.screen = pygame.display.set_mode((w, h), 0)
                hwnd = pygame.display.get_wm_info().get("window")
                if hwnd:
                    ctypes.windll.user32.SetWindowPos(
                        wintypes.HWND(hwnd), None, x, y, w, h, 0x0040)
                    for _ in range(6):
                        pygame.event.pump()
                        pygame.time.delay(30)
                    return
            except Exception:
                pass
        # 非 Windows 或 Win32 失败：退回 SDL 最大化
        try:
            sdl = _SdlRuntime()
            for candidate in range(1, 8):
                handle = sdl.SDL_GetWindowFromID(candidate)
                if handle:
                    sdl.SDL_MaximizeWindow(handle)
                    return
        except Exception:
            pass

    def _teardown_windows(self):
        if getattr(self, "dual_view", None) is not None:
            self.dual_view.close()
            self.dual_view = None

    def _fit_viewport(self, win_w, win_h, virtual_w, virtual_h):
        if win_w / virtual_w <= win_h / virtual_h:
            view_w = win_w
            view_h = max(1, round(win_w * virtual_h / virtual_w))
        else:
            view_h = win_h
            view_w = max(1, round(win_h * virtual_w / virtual_h))
        return pygame.Rect((win_w - view_w) // 2, (win_h - view_h) // 2, view_w, view_h)

    def _update_viewports(self):
        if self.dual_view is not None:
            self.viewports = {}
            for side in (RED_SIDE, BLACK_SIDE):
                w, h = self.dual_view.size(side)
                self.viewports[side] = self._fit_viewport(w, h, CANVAS_WIDTH, CANVAS_HEIGHT)
            self.viewport = self.viewports[RED_SIDE]
            return
        win_w, win_h = self.screen.get_size()
        self.viewport = self._fit_viewport(
            win_w, win_h, DUAL_TOTAL_W if self.dual_mode else CANVAS_WIDTH, CANVAS_HEIGHT
        )
        self.scaled_canvas = pygame.Surface((self.viewport.width, self.viewport.height)).convert()
        self.viewports = {RED_SIDE: self.viewport, BLACK_SIDE: self.viewport}

    def _update_viewport(self):
        self._update_viewports()

    def _to_canvas(self, pos, perspective, viewport=None):
        """把某窗口内坐标换算成 (view_x, view_y, perspective)"""
        vp = viewport or self.viewports[perspective]
        if not vp.collidepoint(pos):
            return None
        x = (pos[0] - vp.x) * CANVAS_WIDTH / vp.width
        y = (pos[1] - vp.y) * CANVAS_HEIGHT / vp.height
        return (x, y, perspective)

    def _window_to_canvas(self, pos):
        """单窗口模式下的坐标换算；双棋盘模式返回 (view_x, view_y, perspective)"""
        if not self.viewport.collidepoint(pos):
            return None
        if self.dual_mode and self.dual_view is None:
            x = (pos[0] - self.viewport.x) * DUAL_TOTAL_W / self.viewport.width
            y = (pos[1] - self.viewport.y) * CANVAS_HEIGHT / self.viewport.height
            if x < COMPACT_VIEW_W:
                # 左侧红方视图只有棋盘区（无侧边栏）
                return (x, y, RED_SIDE)
            return (x - COMPACT_VIEW_W, y, BLACK_SIDE)
        if self.dual_view is not None:
            side = self._event_side()
            return self._to_canvas(pos, side)
        x = (pos[0] - self.viewport.x) * CANVAS_WIDTH / self.viewport.width
        y = (pos[1] - self.viewport.y) * CANVAS_HEIGHT / self.viewport.height
        return (x, y)

    def _event_side(self):
        if getattr(self, "_current_event_side", None) is not None:
            return self._current_event_side
        return RED_SIDE

    @print_function_name
    def new_game(self):
        """开始新游戏"""
        self.board.reset()
        self.ui.reset_move_scroll()
        self.current_turn = RED_SIDE
        self.selected_piece = None
        self.legal_moves = []
        self.text = "GAME BEGIN"
        self.is_paused = True
        self.undo_used = 0        # 本局已用悔棋次数（上限 UNDO_LIMIT，仅人人对弈）
        self.game_over = False
        self.winner = None
        self.end_reason = ""
        self._robot_pending = False
        self._robot_gen += 1  # 局面变了，进行中的思考结果作废
        self._book_trace = []  # 新一局，重新记录机器人开局走法
        self.audio.stop_music()
        self.update_display()

    # 会改变画面的事件类型（其余如鼠标移动、窗口移动事件不用重绘）
    _STATE_DIRTY_EVENTS = (
        pygame.MOUSEBUTTONDOWN, pygame.MOUSEWHEEL, pygame.KEYDOWN,
        pygame.WINDOWSIZECHANGED, pygame.VIDEORESIZE,
    )

    def handle_events(self):
        """处理游戏事件"""
        self._current_event_side = None
        if self.dual_view is not None:
            self._handle_black_window_events(self.dual_view.poll_black_events())
            if not self.running:
                return

        for event in pygame.event.get():
            self._current_event_side = None
            if event.type in self._STATE_DIRTY_EVENTS:
                self._state_dirty = True
            elif event.type == pygame.MOUSEMOTION and self.ui.scrollbar_dragging:
                self._state_dirty = True

            if event.type == pygame.QUIT or \
               (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                self.running = False
                return

            if event.type == pygame.WINDOWCLOSE:
                self.running = False
                return

            if event.type == pygame.WINDOWSIZECHANGED:
                if self.dual_view is not None:
                    # 双窗口模式下只需处理红方（主窗口）；黑方窗口的缩放在 poll_black_events 里
                    size = getattr(event, "size", None)
                    if size is None:
                        size = (getattr(event, "x", 0), getattr(event, "y", 0))
                    if size and size[0] and size[1]:
                        self.handle_resize(size[0], size[1], side=RED_SIDE)
                continue

            if event.type == pygame.VIDEORESIZE:
                self.handle_resize(event.w, event.h)
                continue

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.dual_view is not None:
                    side = self.dual_view.side_of_mouse()
                    if side is None:
                        continue
                    pos = self.dual_view.mouse_pos(side)
                    if pos is None:
                        continue
                    canvas_pos = self._to_canvas(pos, side)
                    if canvas_pos is not None:
                        x, y, _ = canvas_pos
                        # 视角按内容分配（可能已对调），坐标换算仍按窗口视口
                        persp = self.dual_view.view_side_of(side)
                        if self.ui.handle_scrollbar_press((x, y), len(self.board.history)):
                            continue
                        self.handle_mouse_click((x, y), persp)
                    if side == BLACK_SIDE:
                        # 点黑方窗口后把键盘焦点还给主窗口（否则键盘事件收不到）
                        self.dual_view.focus_red()
                else:
                    canvas_pos = self._window_to_canvas(event.pos)
                    if canvas_pos is not None:
                        if self.dual_mode:
                            x, y, perspective = canvas_pos
                            if self.ui.handle_scrollbar_press((x, y), len(self.board.history)):
                                continue
                            self.handle_mouse_click((x, y), perspective)
                        else:
                            if self.ui.handle_scrollbar_press(canvas_pos, len(self.board.history)):
                                continue
                            self.handle_mouse_click(canvas_pos)

            if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self.ui.stop_scrollbar_drag()

            if event.type == pygame.MOUSEMOTION and self.ui.scrollbar_dragging:
                canvas_pos = self._mouse_canvas_pos(event)
                if canvas_pos is not None:
                    x, y, _ = canvas_pos
                    self.ui.drag_scrollbar_to(y, len(self.board.history))

            if event.type == pygame.MOUSEWHEEL:
                canvas_pos = self._mouse_canvas_pos(event)
                if canvas_pos is not None:
                    x, y, _ = canvas_pos
                    if self.ui.is_over_moves((x, y)):
                        self.ui.scroll_moves(event.y, len(self.board.history))

            if event.type == pygame.KEYDOWN:
                self.handle_key_press(event.key)

    def _handle_black_window_events(self, events):
        """黑方窗口的缩放 / 关闭事件（由 DualView 直接从 SDL 队列里取出来）"""
        for kind, data in events:
            if kind == "close":
                self.running = False
                return
            if kind == "resize" and data:
                self.handle_resize(data[0], data[1], side=BLACK_SIDE)

    @staticmethod
    def _event_local_pos(event):
        """单窗口模式下事件自带的本地坐标（pytest 等假事件可能没有 pos）"""
        return getattr(event, "pos", None)

    def _mouse_canvas_pos(self, event):
        if self.dual_view is not None:
            side = self.dual_view.side_of_mouse()
            if side is None:
                return None
            pos = self.dual_view.mouse_pos(side)
            if pos is None:
                return None
            return self._to_canvas(pos, side)
        pos = self._event_local_pos(event)
        if pos is None:
            pos = pygame.mouse.get_pos()
        if self.dual_mode:
            return self._window_to_canvas(pos)
        canvas = self._window_to_canvas(pos)
        if canvas is None:
            return None
        return (canvas[0], canvas[1], RED_SIDE)

    def handle_resize(self, width, height, side=None):
        """处理窗口大小变化"""
        if width <= 0 or height <= 0:
            return
        if self.dual_view is not None:
            side = side or self._current_event_side or RED_SIDE
            width = max(MIN_WINDOW_WIDTH, width)
            height = max(MIN_WINDOW_HEIGHT, height)
            self.dual_view.resize(side, width, height)
            self._update_viewports()
            self._scale_dirty = True
            return
        min_width = (MIN_WINDOW_HEIGHT * DUAL_TOTAL_W // CANVAS_HEIGHT
                     if self.dual_mode else MIN_WINDOW_WIDTH)
        width = max(min_width, width)
        height = max(MIN_WINDOW_HEIGHT, height)
        if FIXED_MAXIMIZED:
            # 固定最大化窗口：只按实际表面尺寸更新视口，不重建窗口
            self.screen = pygame.display.get_surface()
        else:
            self.screen = pygame.display.set_mode((width, height), pygame.RESIZABLE)
        self._update_viewports()
        self._scale_dirty = True

    def handle_mouse_click(self, pos, perspective=None):
        """处理鼠标点击"""
        if perspective is not None:
            self.ui.set_perspective(perspective)
            # 单窗口双棋盘：左侧红方是紧凑视图（board_left 与完整画布不同），
            # 点击前必须把 UI 棋盘布局切到该视角，否则坐标换算错位点不中棋子
            if self.dual_mode and self.dual_view is None:
                self.ui.set_board_layout(perspective == RED_SIDE)

        # Pixabay 音效致谢链接：点击在浏览器打开（暂停时也可用）
        if self.ui.credit_rect.collidepoint(pos):
            import webbrowser
            webbrowser.open(self.ui.credit_url())
            return

        if self.ui.hint_btn_rect.collidepoint(pos):
            self.hints_on = not self.hints_on
            self._state_dirty = True
            return

        if self.ui.lang_btn_rect.collidepoint(pos):
            self.ui.toggle_lang()
            return

        if self.ui.sound_btn_rect.collidepoint(pos):
            self.audio.toggle_mute()
            return

        if self.ui.game_start_btn_rect.collidepoint(pos):
            self.toggle_pause()
            return

        if self.is_paused or self.game_over:
            return

        # 双棋盘模式：每个视角只能操作本方棋子
        # （红方窗口/左半屏只能走红棋，黑方窗口/右半屏只能走黑棋）
        if self.dual_mode and perspective is not None and perspective != self.current_turn:
            return

        # 轮到机器人走子时，忽略人类对棋盘的操作（按钮不受影响）
        if self.robot_side is not None and self.current_turn == self.robot_side:
            return

        board_pos = self.ui.pixel_to_board(pos)
        if board_pos is None:
            return

        if self.selected_piece is not None and board_pos in self.legal_moves:
            self.execute_move(self.selected_piece, board_pos)
            return

        # 目标格在物理规则内可走、但被反复棋禁令拦截 -> 警告音提示
        if self.selected_piece is not None \
                and board_pos in self.board.get_pseudo_legal_moves(self.selected_piece) \
                and (self.selected_piece.pos, board_pos) in \
                self.board._shuttle_forbidden(self.selected_piece.color):
            self.audio.play_warning()
            return  # 保持选中，允许改走其它方向

        clicked_piece = self.board.get_piece(*board_pos)
        if clicked_piece is not None and clicked_piece.color == self.current_turn:
            self.selected_piece = clicked_piece
            self.legal_moves = self.board.get_legal_moves(clicked_piece)
        else:
            self.selected_piece = None
            self.legal_moves = []

    def handle_key_press(self, key):
        """处理键盘按键"""
        if key == pygame.K_m:
            self.audio.toggle_mute()
            return

        if key == pygame.K_l:
            self.ui.toggle_lang()
            return

        if key == pygame.K_b:
            # 手动对调两个窗口显示的红黑视角（窗口不动，只换内容）。
            # WSLg 会丢弃零星提交的单帧，对调后连续强刷若干帧确保两个窗口都重绘
            if self.dual_view is not None:
                self.dual_view.toggle_content_swap()
                self._state_dirty = True
                self._scale_dirty = True
                self._repaint_boost = 15
            return

        if key == pygame.K_a:
            # 人机对弈循环：关闭 -> 初级 -> 中级 -> 高级 -> 关闭
            self._cycle_robot_level()
            return

        # 数字键直达对弈模式：0=人人对弈 1=初级 2=中级 3=高级
        _mode_keys = {pygame.K_0: None, pygame.K_1: "easy",
                      pygame.K_2: "medium", pygame.K_3: "hard"}
        if key in _mode_keys:
            self._set_robot(_mode_keys[key])
            return

        if key == pygame.K_c:
            # 初级提示开关（危险落点/威胁棋子标记）
            self.hints_on = not self.hints_on
            self._state_dirty = True
            return

        if key == pygame.K_d:
            self.dual_mode = not self.dual_mode
            self.init_display()
            return

        if key == pygame.K_t:
            # 双窗口需要副屏：没有副屏时 T 不切换到双窗口
            if not self.dual_mode:
                self.dual_mode = True
                self.two_window = self._display_count >= 2
            elif self._display_count >= 2:
                self.two_window = not self.two_window
            else:
                self.two_window = False
            self.init_display()
            return

        if self.game_over:
            if key in (pygame.K_r, pygame.K_RETURN):
                self.new_game()
                self.is_paused = False
                self.text = 'GAME IS RUNNING'
                self.audio.play_start()
                self.audio.play_music()
                self._maybe_schedule_robot()
            elif key == pygame.K_u:
                self.undo_move()
            return

        if key == pygame.K_RETURN:
            self.toggle_pause()
        elif key == pygame.K_r:
            self.new_game()
            self.is_paused = False
            self.text = 'GAME IS RUNNING'
            self.audio.play_start()
            self.audio.play_music()
            self._maybe_schedule_robot()
        elif key == pygame.K_u and not self.is_paused:
            self.undo_move()

    def toggle_pause(self):
        """切换暂停状态"""
        if self.game_over:
            return

        self.is_paused = not self.is_paused

        if self.is_paused:
            self.audio.play_pause()
            self.audio.pause_music()
            self.text = 'GAME PAUSE'
        else:
            self.audio.play_start()
            if self.text == 'GAME BEGIN':
                self.audio.play_music()
            else:
                self.audio.unpause_music()
            self.text = 'GAME IS RUNNING'
            self._maybe_schedule_robot()

    def execute_move(self, piece, to_pos):
        """执行走子并检查胜负"""
        # 机器人开局走法记账（走子前的局面 + 走法，终局时按胜负回写棋谱库）
        if self.robot_side is not None and piece.color == self.robot_side \
                and len(self.board.history) < self.book.max_plies:
            self._book_trace.append((
                OpeningBook.board_key(self.board, self.robot_side),
                OpeningBook.move_key(piece.pos, to_pos)))

        record = self.board.make_move(piece, to_pos[0], to_pos[1])
        if record is None:
            return False
        if self.robot_side is not None and record.piece.color == self.robot_side:
            record.by_robot = True  # 棋谱里给机器人着法加 ◆ 标记

        if record.captured is not None:
            self.audio.play_capture(record.piece.piece_type)  # 按攻方棋子播厮杀音
        else:
            self.audio.play_move()

        self.selected_piece = None
        self.legal_moves = []
        self.ui.reset_move_scroll()

        enemy = self.board.opponent(self.current_turn)
        if record.captured is not None and record.captured.piece_type == KING:
            self.end_game(self.current_turn, "general_captured")
        elif not self.board.has_legal_moves(enemy):
            reason = "checkmate" if self.board.is_in_check(enemy) else "stalemate"
            self.end_game(self.current_turn, reason)
        else:
            self.current_turn = enemy
            if self.board.is_in_check(enemy):
                # 将军喊声：与杀子/落子声间隔 0.1s 即刻播放
                self.audio.play_check_delayed(0.1)

        self._maybe_schedule_robot()
        return True

    # ---------- 机器人对弈 ----------
    _ROBOT_CYCLE = (None, "easy", "medium", "hard")

    def _cycle_robot_level(self):
        """A 键：关闭 -> 初级 -> 中级 -> 高级 -> 关闭"""
        cur = None if self.robot_side is None else self.robot_level
        try:
            nxt = self._ROBOT_CYCLE[(self._ROBOT_CYCLE.index(cur) + 1) % len(self._ROBOT_CYCLE)]
        except ValueError:
            nxt = "easy"
        self._set_robot(nxt)

    def _set_robot(self, level):
        """直接设置对弈模式：None=人人对弈 / easy 初级 / medium 中级 / hard 高级"""
        if level is None:
            self.robot_side = None
            self._robot_pending = False
            self._robot_gen += 1  # 关闭人机，进行中的思考结果作废
        else:
            self.robot_level = level
            self.ai.set_level(level)
            self.robot_side = self._robot_home_side
            if self.current_turn == self.robot_side and not self.is_paused and not self.game_over:
                self._schedule_robot()
        self._undo_visible = self.robot_side is None
        # 模式默认值：初级开提示，其他模式关提示（玩家可再手动切换）
        self.hints_on = (level == "easy")
        self._sync_display_for_robot()
        self._state_dirty = True

    def _sync_display_for_robot(self):
        """人机对弈 -> 单窗口单棋盘；双人对弈 -> 恢复双棋盘/双窗口"""
        want_dual = DUAL_SCREEN and self.robot_side is None
        if want_dual == self.dual_mode:
            return
        self.dual_mode = want_dual
        self.two_window = want_dual and TWO_WINDOW and self._display_count >= 2
        self.init_display()

    def _maybe_schedule_robot(self):
        """轮到机器人且对局进行中时，安排它思考（带一点延迟，让玩家看清自己刚走的棋）"""
        if self.robot_side is None or self.game_over or self.is_paused:
            return
        if self.current_turn == self.robot_side:
            self._schedule_robot()

    def _schedule_robot(self):
        self._robot_pending = True
        self._robot_since = time.monotonic()
        self._state_dirty = True

    def _run_robot(self):
        """机器人思考（后台线程，不阻塞界面）并落地结果"""
        # 应用思考结果（带代数校验：期间悔棋/重开则作废）
        if self._robot_result is not None and not self._robot_thinking:
            result, gen = self._robot_result
            self._robot_result = None
            if result is None:
                # 搜索没给出走法：用快速走法兜底（优先吃子），没棋可走判负
                if gen == self._robot_gen and not self.game_over \
                        and self.robot_side is not None and self.current_turn == self.robot_side:
                    move = self._quick_move(self.robot_side)
                    if move is None:
                        self._end_robot_no_moves()
                    else:
                        print("[robot] 搜索未出招，使用快速走法")
                        self._robot_retries = 0
                        self.execute_move(move[0], move[1])
                else:
                    self._robot_retries = 0
            elif gen == self._robot_gen and not self.game_over \
                    and self.robot_side is not None and self.current_turn == self.robot_side:
                from_pos, to_pos = result
                piece = self.board.get_piece(*from_pos)
                if piece is not None and piece.color == self.robot_side:
                    self._robot_retries = 0
                    self.execute_move(piece, to_pos)
            self._state_dirty = True

        # 看门狗：思考超时未出招 -> 快速走法顶替；无棋可走 -> 判负
        if self._robot_thinking:
            if time.monotonic() - self._robot_think_start > ROBOT_TIMEOUT:
                self._robot_gen += 1      # 作废线程结果（落地时代数不匹配会被丢弃）
                self._robot_thinking = False
                self._robot_result = None
                print(f"[robot] 思考超过 {ROBOT_TIMEOUT}s，用快速走法顶替")
                move = self._quick_move(self.robot_side)
                if move is None:
                    self._end_robot_no_moves()
                else:
                    self._robot_retries = 0
                    self.execute_move(move[0], move[1])
                self._state_dirty = True
            return

        if not self._robot_pending:
            return
        if self.game_over or self.is_paused or self.robot_side is None \
                or self.current_turn != self.robot_side:
            self._robot_pending = False
            return
        # 短暂停顿，让玩家先看到自己刚走的那步
        if time.monotonic() - self._robot_since < 0.4:
            return
        # 开局阶段先查学到的棋谱：命中就直接走（秒出且是历史验证过的好棋）
        book_move = self.book.pick(self.board, self.robot_side)
        if book_move is not None:
            self._robot_pending = False
            piece = self.board.get_piece(*book_move[0])
            if piece is not None and piece.color == self.robot_side:
                self._robot_retries = 0
                self.execute_move(piece, book_move[1])
                self._state_dirty = True
                return
        self._robot_pending = False
        self._robot_thinking = True
        self._robot_think_start = time.monotonic()
        self._robot_gen += 1
        gen = self._robot_gen
        snapshot = copy.deepcopy(self.board)  # 线程只读快照，不碰真实棋盘
        side = self.robot_side

        def _think():
            try:
                move = self.ai.choose_move(snapshot, side)
            except Exception as exc:
                print(f"机器人思考失败: {exc}")
                move = None
            self._robot_result = (move, gen)
            self._robot_thinking = False

        threading.Thread(target=_think, daemon=True).start()

    def _quick_move(self, color):
        """超时顶替走法：优先吃最大的子，否则随机走一格；无棋可走返回 None"""
        moves = []
        for piece in self.board.all_pieces(color):
            for to in self.board.get_legal_moves(piece):
                moves.append((piece, to))
        if not moves:
            return None
        captures = [(p, t) for p, t in moves if self.board.get_piece(*t) is not None]
        if captures:
            captures.sort(key=lambda m: self.board.get_piece(*m[1]).value, reverse=True)
            return captures[0]
        return self.ai._rng.choice(moves)

    def _end_robot_no_moves(self):
        """机器人无棋可走：被将死按将死判，否则困毙判"""
        reason = "checkmate" if self.board.is_in_check(self.robot_side) else "stalemate"
        self.end_game(self.board.opponent(self.robot_side), reason)

    def end_game(self, winner, reason):
        """结束对局"""
        self.game_over = True
        self.winner = winner
        self.end_reason = reason
        self.is_paused = True
        self.text = "RED WINS" if winner == RED_SIDE else "BLACK WINS"
        self.audio.pause_music()
        if self.robot_side is not None and winner == self.robot_side:
            self.audio.play_lose()      # 输给机器人
        else:
            self.audio.play_victory()   # 凯旋号角（人人对弈或战胜机器人）
        # 把本局机器人的开局走法按胜负回写棋谱库（机器学习）
        if self.robot_side is not None and self._book_trace:
            self.book.record_game(self._book_trace, winner == self.robot_side)
            self._book_trace = []

    def undo_move(self):
        """悔棋（仅人人对弈生效，每局限 UNDO_LIMIT 次）"""
        if self.robot_side is not None:
            return  # 人机对弈不允许悔棋
        if not self.board.history:
            return
        if self.undo_used >= UNDO_LIMIT:
            self.audio.play_warning()  # 悔棋次数已用完
            return

        self._robot_pending = False
        self._robot_gen += 1  # 局面变了，进行中的思考结果作废
        rec = self.board.undo()
        if rec is not None and rec.by_robot and self._book_trace:
            self._book_trace.pop()  # 悔掉的机器人走法不计入学习
        self.current_turn = self.board.opponent(self.current_turn)
        # 继续回退直到轮到人类走子（跳过机器人的那步）
        while self.board.history and self.robot_side is not None \
                and self.current_turn == self.robot_side:
            rec = self.board.undo()
            if rec is not None and rec.by_robot and self._book_trace:
                self._book_trace.pop()
            self.current_turn = self.board.opponent(self.current_turn)

        self.ui.reset_move_scroll()
        self.selected_piece = None
        self.legal_moves = []

        if self.game_over:
            self.game_over = False
            self.winner = None
            self.end_reason = ""
            self.is_paused = False
            self.text = 'GAME IS RUNNING'

        self.undo_used += 1
        self._state_dirty = True
        self.audio.play_pause()

    def _robot_panel_line(self):
        """侧边栏副标题：对弈模式（双人 / AI 执哪方·等级），常驻显示"""
        if self.robot_side is None:
            return self.ui.tr("pvp")
        side_name = self.ui.tr("black") if self.robot_side == BLACK_SIDE else self.ui.tr("red")
        level_name = self.ui.tr(f"level_{self.robot_level}")
        return f"{self.ui.tr('robot_on')} {side_name}·{level_name}"

    def _draw_easy_hints(self, surface, perspective):
        """初级提示（C 键/"示"按钮开关，人机·初级默认开）：
        颜色归属攻击方——红方的威胁用亮黄、黑方（含AI）的威胁用蓝
        人机对弈：仅提示 AI 对人类一方的威胁（蓝圈+蓝虚线箭头）
        人人对弈·双棋盘：各视角只画来自对方对本方的威胁（圈+箭头）
        人人对弈·单棋盘：双方威胁都画圈，但省略箭头避免交叉混乱
        选中棋子后，落子即会被杀的落点标红 X"""
        if not self.hints_on:
            return
        if self.game_over or self.is_paused:
            return
        if self.robot_side is not None:
            if self.current_turn == self.robot_side:
                return  # 机器人走子时隐藏
            color_map = {self.robot_side: self.ui.THREAT_X_COLOR}
            show_arrows = True
        else:
            color_map = {RED_SIDE: HIGHLIGHT_COLOR,
                         BLACK_SIDE: self.ui.THREAT_X_COLOR}
            if self.dual_mode:
                # 双棋盘：本视角只画对方对本方的威胁
                attacker = self.board.opponent(perspective)
                color_map = {attacker: color_map[attacker]}
                show_arrows = True
            else:
                show_arrows = False  # 单棋盘省略箭头，只画威胁圈
        threat_groups = []
        for atk, color in color_map.items():
            victim_side = self.board.opponent(atk)
            threatened, arrows = set(), []
            for p in self.board.all_pieces(victim_side):
                for attacker in self.board.attackers_of(p.col, p.row, atk):
                    threatened.add((p.col, p.row))
                    if show_arrows:
                        arrows.append(((attacker.col, attacker.row), (p.col, p.row)))
            if threatened:
                threat_groups.append((color, threatened, arrows))
        # 选中棋子的危险落点（落子后被攻击）→ 按走子方着色（红方红叉/黑方黑叉）
        danger = set()
        danger_color = None
        sel = self.selected_piece
        if sel is not None:
            danger_color = RED if sel.color == RED_SIDE else BLACK
            enemy = self.board.opponent(sel.color)
            for col, row in self.board.get_legal_moves(sel):
                record = self.board.make_move(sel, col, row)
                if record is not None:
                    if self.board.is_square_attacked(col, row, enemy):
                        danger.add((col, row))
                    self.board.undo()
        self.ui.draw_easy_hints(surface, danger, threat_groups, danger_color)

    def _draw_robot_status(self, surface):
        """棋盘上方只在机器人思考时显示提示（等级信息常驻侧边栏，不再占用这里）"""
        if self.robot_side is None or self.game_over:
            return
        if self.current_turn == self.robot_side and not self.is_paused:
            img = self.ui.subtitle_font.render(
                self.ui.tr("robot_thinking"), True, HIGHLIGHT_COLOR)
            surface.blit(img, img.get_rect(center=(self.ui.board_cx, 74)))

    def _draw_view(self, surface, perspective, compact=False):
        """绘制单个视角（红方视角或黑方视角）

        compact=True 时只画棋盘区（单窗口双棋盘的左视图），
        省略对局面板/操作说明/按钮/棋谱（只保留一份在右视图）
        """
        self.ui.undo_visible = self._undo_visible
        self.ui.set_board_layout(compact)
        self.ui.set_perspective(perspective)
        surface.fill(EMPTY_FILLED_COLOR)

        self.ui.draw_game_area(surface)
        if not compact:
            self.ui.draw_rules_pane(surface)
            self.ui.draw_sidebar(surface)

        last_move = self.board.history[-1] if self.board.history else None
        self.ui.draw_last_move(surface, last_move)

        for piece in self.board.all_pieces():
            center = self.ui.board_to_pixel(*piece.pos)
            piece.draw(surface, center, self.ui.piece_font,
                       selected=(piece is self.selected_piece))

        self.ui.draw_legal_moves(surface, self.board, self.legal_moves)
        self._draw_easy_hints(surface, perspective)
        undo_info = ((UNDO_LIMIT - self.undo_used, UNDO_LIMIT)
                     if self.robot_side is None else None)
        self.ui.draw_turn_indicator(
            surface, self.current_turn,
            self.board.is_in_check(self.current_turn) and not self.game_over,
            undo_info=undo_info,
        )
        self._draw_robot_status(surface)

        if compact:
            self.ui.draw_score(
                surface,
                self.board.material_score(RED_SIDE),
                self.board.material_score(BLACK_SIDE),
            )
            if self.game_over:
                self.ui.draw_text(surface, self.text, self.end_reason or None)
            else:
                subtext = "press_enter" if self.text == 'GAME BEGIN' else None
                self.ui.draw_text(surface, self.text, subtext)
            return

        self.ui.draw_instructions(surface, SCORE_COLOR)
        self.ui.draw_score(
            surface,
            self.board.material_score(RED_SIDE),
            self.board.material_score(BLACK_SIDE),
        )
        self.ui.draw_history_area(
            surface, self.board.history,
            self.board.captured_by(RED_SIDE),
            self.board.captured_by(self.board.opponent(RED_SIDE)),
            self._robot_panel_line(),
        )

        if self.game_over:
            self.ui.draw_text(surface, self.text, self.end_reason or None)
        else:
            subtext = "press_enter" if self.text == 'GAME BEGIN' else None
            self.ui.draw_text(surface, self.text, subtext)

        self.ui.draw_buttons(
            surface, self.audio.is_muted, self.is_paused,
            self.resources.sound_on_img, self.resources.sound_off_img,
            self.resources.game_start_img, self.resources.game_pause_img
        )
        self.ui.draw_hint_button(surface, self.hints_on)
        self.ui.draw_lang_button(surface)
        self.ui.draw_credit(surface)

    def update_display(self):
        """更新游戏显示；内容重画只在 _state_dirty 时做，缩放输出按需做"""
        if self.dual_view is not None:
            if self._view_canvases is None:
                self._view_canvases = {
                    RED_SIDE: pygame.Surface((CANVAS_WIDTH, CANVAS_HEIGHT)).convert(),
                    BLACK_SIDE: pygame.Surface((CANVAS_WIDTH, CANVAS_HEIGHT)).convert(),
                }
                self._state_dirty = True
            if self._state_dirty:
                for window_side in (RED_SIDE, BLACK_SIDE):
                    # 每个窗口画它被分配的视角（内容可对调）
                    self._draw_view(
                        self._view_canvases[window_side],
                        self.dual_view.view_side_of(window_side))
            for window_side in (RED_SIDE, BLACK_SIDE):
                self.dual_view.present(
                    window_side, self._view_canvases[window_side], self.viewports[window_side]
                )
            # 红方窗口是 pygame 主窗口：blit 完要 flip 才会显示；
            # 黑方窗口在 present 里已经用 SDL_UpdateWindowSurface 刷新过了
            self.dual_view.present_red_done()
            return

        if self.dual_mode:
            if self._state_dirty:
                # 左侧红方视图：只画棋盘区（省略对局面板，避免两份重复）
                red_rect = pygame.Rect(0, 0, COMPACT_VIEW_W, CANVAS_HEIGHT)
                self._draw_view(self.dual_canvas.subsurface(red_rect), RED_SIDE, compact=True)
                # 右侧黑方视图：棋盘 + 完整侧边栏
                black_rect = pygame.Rect(COMPACT_VIEW_W, 0, CANVAS_WIDTH, CANVAS_HEIGHT)
                self._draw_view(self.dual_canvas.subsurface(black_rect), BLACK_SIDE)
            pygame.transform.smoothscale(
                self.dual_canvas, (self.viewport.width, self.viewport.height), self.scaled_canvas
            )
        else:
            if self._state_dirty:
                self._draw_view(self.canvas, RED_SIDE)
            pygame.transform.smoothscale(
                self.canvas, (self.viewport.width, self.viewport.height), self.scaled_canvas
            )

        self.screen.fill(BLACK)
        self.screen.blit(self.scaled_canvas, self.viewport.topleft)
        pygame.display.update()

    def run(self):
        """运行游戏主循环；只在状态/尺寸变化时重绘，空闲帧只泵事件"""
        self.new_game()

        while self.running:
            self.handle_events()
            self._run_robot()
            self._poll_window_size()
            if self._state_dirty or self._scale_dirty or self._repaint_boost > 0:
                self.update_display()
                self._state_dirty = False
                self._scale_dirty = False
                if self._repaint_boost > 0:
                    self._repaint_boost -= 1
            self.clock.tick(60)

        self._teardown_windows()
        self.audio.stop_music()
        pygame.quit()


if __name__ == "__main__":
    game = ChineseChessGame()
    game.run()
