"""Pluggable ScreenCapturer implementations (DXGI/Windows, ScreenCaptureKit/macOS, mss, ReplayCapturer)."""

from __future__ import annotations

import platform
from dataclasses import dataclass
from typing import Optional, Protocol

import numpy as np


@dataclass(frozen=True)
class WindowRect:
    left: int
    top: int
    width: int
    height: int
    dpi_scale: float = 1.0
    title: str = "RadScribe Mock PACS"


class ScreenCapturer(Protocol):
    def get_active_window_rect(self) -> WindowRect: ...
    def grab_region(self, rect: WindowRect) -> np.ndarray:
        """Return RGB uint8 array of shape (H, W, 3)."""
        ...


class ReplayCapturer:
    """Deterministic frame capturer for CI benchmarks and zero-PACS local demos."""

    def __init__(self, frames: list[np.ndarray], window_rect: Optional[WindowRect] = None) -> None:
        if not frames:
            raise ValueError("ReplayCapturer requires at least one RGB frame")
        self._frames = frames
        self._index = 0
        h, w = frames[0].shape[:2]
        self._rect = window_rect or WindowRect(left=0, top=0, width=w, height=h, dpi_scale=1.0)

    def get_active_window_rect(self) -> WindowRect:
        return self._rect

    def grab_region(self, rect: WindowRect) -> np.ndarray:
        frame = self._frames[min(self._index, len(self._frames) - 1)]
        if self._index < len(self._frames) - 1:
            self._index += 1
        return frame.copy()

    def set_frame_index(self, idx: int) -> None:
        self._index = max(0, min(idx, len(self._frames) - 1))


class MssScreenCapturer:
    """Cross-platform fallback capturer using mss (works on Windows/macOS/Linux)."""

    def __init__(self, monitor_index: int = 1) -> None:
        import mss  # type: ignore

        self._sct = mss.mss()
        self._monitor = self._sct.monitors[monitor_index]

    def get_active_window_rect(self) -> WindowRect:
        return WindowRect(
            left=int(self._monitor["left"]),
            top=int(self._monitor["top"]),
            width=int(self._monitor["width"]),
            height=int(self._monitor["height"]),
        )

    def grab_region(self, rect: WindowRect) -> np.ndarray:
        raw = self._sct.grab({"left": rect.left, "top": rect.top, "width": rect.width, "height": rect.height})
        bgra = np.asarray(raw, dtype=np.uint8)
        return bgra[:, :, [2, 1, 0]].copy()


class DxgiWindowsCapturer:
    """Zero-copy Windows DXGI capturer via dxcam/bettercam with Win32 window rect tracking."""

    def __init__(self) -> None:
        try:
            import bettercam as cam_lib  # type: ignore
        except ImportError:
            import dxcam as cam_lib  # type: ignore
        self._camera = cam_lib.create(output_color="RGB")

    def get_active_window_rect(self) -> WindowRect:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        rect = wintypes.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(rect))
        pt = wintypes.POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        dpi = 96
        try:
            dpi = user32.GetDpiForWindow(hwnd)
        except Exception:
            dpi = 96
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        return WindowRect(
            left=int(pt.x),
            top=int(pt.y),
            width=max(320, int(rect.right - rect.left)),
            height=max(240, int(rect.bottom - rect.top)),
            dpi_scale=round(dpi / 96.0, 2),
            title=buf.value,
        )

    def grab_region(self, rect: WindowRect) -> np.ndarray:
        region = (rect.left, rect.top, rect.left + rect.width, rect.top + rect.height)
        frame = self._camera.grab(region=region)
        if frame is None:
            raise RuntimeError("DXGI grab returned None; retry or fall back to mss")
        return frame


def create_default_capturer() -> ScreenCapturer:
    if platform.system() == "Windows":
        try:
            return DxgiWindowsCapturer()
        except Exception:
            return MssScreenCapturer()
    return MssScreenCapturer()
