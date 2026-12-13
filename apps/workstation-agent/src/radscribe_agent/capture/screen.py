"""Pluggable ScreenCapturer implementations with Dual-Monitor diagnostic display support.

Supports selecting Monitor 1, Monitor 2, or Both monitors independently without
cross-monitor DPI or virtual-desktop coordinate distortion.
"""

from __future__ import annotations

import platform
from dataclasses import dataclass
from typing import Optional, Protocol

import numpy as np
from radscribe_schemas import MonitorInfo, MonitorSelectionMode


@dataclass(frozen=True)
class WindowRect:
    left: int
    top: int
    width: int
    height: int
    dpi_scale: float = 1.0
    title: str = "RadScribe Mock PACS"
    monitor_id: str = "monitor_1"


def resolve_active_monitor_ids(
    available: list[MonitorInfo],
    selection_mode: MonitorSelectionMode,
) -> list[str]:
    """Resolve logical active monitor IDs based on the radiologist's monitor selection."""
    ids = [m.monitor_id for m in available]
    if not ids:
        return ["monitor_1"]
    if selection_mode == MonitorSelectionMode.MONITOR_1:
        return [ids[0]]
    if selection_mode == MonitorSelectionMode.MONITOR_2:
        return [ids[1]] if len(ids) > 1 else [ids[0]]
    # BOTH: select first two diagnostic displays (or single display if only one attached)
    return ids[:2]


class ScreenCapturer(Protocol):
    def list_monitors(self) -> list[MonitorInfo]: ...
    def get_active_window_rect(self) -> WindowRect: ...
    def grab_region(self, rect: WindowRect) -> np.ndarray:
        """Return RGB uint8 array of shape (H, W, 3)."""
        ...
    def grab_monitor(self, monitor_id: str) -> np.ndarray:
        """Capture full frame for a specific diagnostic monitor ID."""
        ...


class ReplayCapturer:
    """Deterministic single- or dual-monitor frame capturer for CI benchmarks and zero-PACS demos."""

    def __init__(
        self,
        frames: list[np.ndarray],
        window_rect: Optional[WindowRect] = None,
        secondary_frames: Optional[list[np.ndarray]] = None,
    ) -> None:
        if not frames:
            raise ValueError("ReplayCapturer requires at least one RGB frame")
        self._frames_by_monitor: dict[str, list[np.ndarray]] = {"monitor_1": frames}
        self._indices: dict[str, int] = {"monitor_1": 0}
        h1, w1 = frames[0].shape[:2]
        self._rect = window_rect or WindowRect(
            left=0, top=0, width=w1, height=h1, dpi_scale=1.0, monitor_id="monitor_1"
        )
        self._monitors: list[MonitorInfo] = [
            MonitorInfo(
                monitor_id="monitor_1",
                os_index=1,
                label="Monitor 1 — Left Diagnostic (Primary)",
                left=0,
                top=0,
                width=w1,
                height=h1,
                dpi_scale=self._rect.dpi_scale,
                is_primary=True,
            )
        ]
        if secondary_frames:
            h2, w2 = secondary_frames[0].shape[:2]
            self._frames_by_monitor["monitor_2"] = secondary_frames
            self._indices["monitor_2"] = 0
            self._monitors.append(
                MonitorInfo(
                    monitor_id="monitor_2",
                    os_index=2,
                    label="Monitor 2 — Right Diagnostic (Comparison)",
                    left=w1,
                    top=0,
                    width=w2,
                    height=h2,
                    dpi_scale=1.25,
                    is_primary=False,
                )
            )
        else:
            # Expose virtual second monitor mirroring frames so dual-monitor demos work out of the box
            self._frames_by_monitor["monitor_2"] = frames
            self._indices["monitor_2"] = 0
            self._monitors.append(
                MonitorInfo(
                    monitor_id="monitor_2",
                    os_index=2,
                    label="Monitor 2 — Right Diagnostic (Comparison)",
                    left=w1,
                    top=0,
                    width=w1,
                    height=h1,
                    dpi_scale=1.0,
                    is_primary=False,
                )
            )

    def list_monitors(self) -> list[MonitorInfo]:
        return list(self._monitors)

    def get_active_window_rect(self) -> WindowRect:
        return self._rect

    def grab_region(self, rect: WindowRect) -> np.ndarray:
        return self.grab_monitor(rect.monitor_id or "monitor_1")

    def grab_monitor(self, monitor_id: str) -> np.ndarray:
        frames = self._frames_by_monitor.get(monitor_id, self._frames_by_monitor["monitor_1"])
        idx = self._indices.get(monitor_id, 0)
        frame = frames[min(idx, len(frames) - 1)]
        if idx < len(frames) - 1:
            self._indices[monitor_id] = idx + 1
        return frame.copy()

    def set_frame_index(self, idx: int, monitor_id: str = "monitor_1") -> None:
        frames = self._frames_by_monitor.get(monitor_id, self._frames_by_monitor["monitor_1"])
        self._indices[monitor_id] = max(0, min(idx, len(frames) - 1))


class MssScreenCapturer:
    """Cross-platform multi-monitor capturer using mss (works on Windows/macOS/Linux)."""

    def __init__(self, monitor_index: int = 1) -> None:
        import mss  # type: ignore

        self._sct = mss.mss()
        physical = self._sct.monitors[1:] if len(self._sct.monitors) > 1 else self._sct.monitors
        self._monitors: list[MonitorInfo] = []
        self._raw_by_id: dict[str, dict[str, int]] = {}
        for idx, mon in enumerate(physical, start=1):
            mid = f"monitor_{idx}"
            self._raw_by_id[mid] = mon
            self._monitors.append(
                MonitorInfo(
                    monitor_id=mid,
                    os_index=idx,
                    label=f"Monitor {idx} ({int(mon['width'])}×{int(mon['height'])})"
                    + (" · Primary" if idx == 1 else ""),
                    left=int(mon["left"]),
                    top=int(mon["top"]),
                    width=int(mon["width"]),
                    height=int(mon["height"]),
                    dpi_scale=1.0,
                    is_primary=(idx == 1),
                )
            )
        default_id = f"monitor_{max(1, min(monitor_index, len(self._monitors)))}"
        self._default_monitor_id = default_id

    def list_monitors(self) -> list[MonitorInfo]:
        return list(self._monitors)

    def get_active_window_rect(self) -> WindowRect:
        mon = self._raw_by_id[self._default_monitor_id]
        return WindowRect(
            left=int(mon["left"]),
            top=int(mon["top"]),
            width=int(mon["width"]),
            height=int(mon["height"]),
            monitor_id=self._default_monitor_id,
        )

    def grab_region(self, rect: WindowRect) -> np.ndarray:
        raw = self._sct.grab({"left": rect.left, "top": rect.top, "width": rect.width, "height": rect.height})
        bgra = np.asarray(raw, dtype=np.uint8)
        return bgra[:, :, [2, 1, 0]].copy()

    def grab_monitor(self, monitor_id: str) -> np.ndarray:
        mon = self._raw_by_id.get(monitor_id, self._raw_by_id[self._default_monitor_id])
        raw = self._sct.grab(mon)
        bgra = np.asarray(raw, dtype=np.uint8)
        return bgra[:, :, [2, 1, 0]].copy()


def _enumerate_windows_monitors() -> list[MonitorInfo]:
    """Enumerate physical Windows displays with per-monitor DPI scaling via Win32 API."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    try:
        shcore = ctypes.windll.shcore
    except Exception:
        shcore = None

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
            ("szDevice", wintypes.WCHAR * 32),
        ]

    collected: list[MonitorInfo] = []
    MONITORENUMPROC = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
    )

    def _cb(hmon: int, _hdc: int, _lprc: Any, _data: int) -> bool:
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            return True
        dpi_scale = 1.0
        if shcore is not None:
            try:
                dpi_x = wintypes.UINT(96)
                dpi_y = wintypes.UINT(96)
                if shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y)) == 0:
                    dpi_scale = round(max(0.5, min(4.0, dpi_x.value / 96.0)), 2)
            except Exception:
                dpi_scale = 1.0
        idx = len(collected) + 1
        w = max(320, int(info.rcMonitor.right - info.rcMonitor.left))
        h = max(240, int(info.rcMonitor.bottom - info.rcMonitor.top))
        is_primary = bool(info.dwFlags & 1)
        collected.append(
            MonitorInfo(
                monitor_id=f"monitor_{idx}",
                os_index=idx,
                label=f"Monitor {idx} ({w}×{h})" + (" · Primary" if is_primary else ""),
                left=int(info.rcMonitor.left),
                top=int(info.rcMonitor.top),
                width=w,
                height=h,
                dpi_scale=dpi_scale,
                is_primary=is_primary,
            )
        )
        return True

    user32.EnumDisplayMonitors(0, 0, MONITORENUMPROC(_cb), 0)
    # Sort so primary monitor is monitor_1, then left-to-right
    collected.sort(key=lambda m: (not m.is_primary, m.left, m.top))
    reindexed: list[MonitorInfo] = []
    for i, m in enumerate(collected, start=1):
        reindexed.append(
            m.model_copy(
                update={
                    "monitor_id": f"monitor_{i}",
                    "os_index": i,
                    "label": f"Monitor {i} ({m.width}×{m.height})" + (" · Primary" if m.is_primary else ""),
                }
            )
        )
    return reindexed


class DxgiWindowsCapturer:
    """Zero-copy Windows DXGI capturer supporting dual diagnostic displays + mss fallback."""

    def __init__(self) -> None:
        try:
            import bettercam as cam_lib  # type: ignore
        except ImportError:
            import dxcam as cam_lib  # type: ignore
        self._cam_lib = cam_lib
        self._monitors = _enumerate_windows_monitors()
        self._cameras: dict[str, Any] = {}
        self._fallback_mss: Optional[MssScreenCapturer] = None

        for idx, mon in enumerate(self._monitors):
            try:
                self._cameras[mon.monitor_id] = cam_lib.create(output_idx=idx, output_color="RGB")
            except Exception:
                # Some secondary displays may be on a second GPU adapter; fall back to mss
                pass

    def list_monitors(self) -> list[MonitorInfo]:
        return list(self._monitors)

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
        cx, cy = int(pt.x) + int(rect.right - rect.left) // 2, int(pt.y) + int(rect.bottom - rect.top) // 2
        matched_id = "monitor_1"
        for m in self._monitors:
            if m.left <= cx < (m.left + m.width) and m.top <= cy < (m.top + m.height):
                matched_id = m.monitor_id
                break
        return WindowRect(
            left=int(pt.x),
            top=int(pt.y),
            width=max(320, int(rect.right - rect.left)),
            height=max(240, int(rect.bottom - rect.top)),
            dpi_scale=round(dpi / 96.0, 2),
            title=buf.value,
            monitor_id=matched_id,
        )

    def grab_region(self, rect: WindowRect) -> np.ndarray:
        cam = self._cameras.get(rect.monitor_id)
        if cam is not None:
            mon = next((m for m in self._monitors if m.monitor_id == rect.monitor_id), None)
            if mon is not None:
                rx1 = max(0, rect.left - mon.left)
                ry1 = max(0, rect.top - mon.top)
                rx2 = min(mon.width, rx1 + rect.width)
                ry2 = min(mon.height, ry1 + rect.height)
                frame = cam.grab(region=(rx1, ry1, rx2, ry2))
                if frame is not None:
                    return frame
        if self._fallback_mss is None:
            self._fallback_mss = MssScreenCapturer()
        return self._fallback_mss.grab_region(rect)

    def grab_monitor(self, monitor_id: str) -> np.ndarray:
        cam = self._cameras.get(monitor_id)
        if cam is not None:
            frame = cam.grab()
            if frame is not None:
                return frame
        if self._fallback_mss is None:
            self._fallback_mss = MssScreenCapturer()
        return self._fallback_mss.grab_monitor(monitor_id)


def create_default_capturer() -> ScreenCapturer:
    if platform.system() == "Windows":
        try:
            return DxgiWindowsCapturer()
        except Exception:
            return MssScreenCapturer()
    return MssScreenCapturer()
