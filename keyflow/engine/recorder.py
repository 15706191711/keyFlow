from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from keyflow.deps import get_keyboard
from keyflow.models import MacroStep
from keyflow.util_keys import (
    MODIFIER_KEY_NAMES,
    build_combo,
    merge_pressed_modifiers_into,
    normalize_key_name,
)


# 多键组合（如 Ctrl+Shift+Tab）两键之间常见间隔 >150ms；窗口过短会先落成 ctrl+shift 再单独 tab。
DEFAULT_CHORD_WINDOW_MS: int = 450


@dataclass
class RecorderConfig:
    chord_window_ms: int = DEFAULT_CHORD_WINDOW_MS
    record_delay_threshold_ms: int = 10


class MacroRecorder:
    """
    简化版录制器：
    - 用“和弦窗口”把短时间内按下的键合并为一次 combo（如 Ctrl+Tab）
    - 不支持复杂的“按下/松开”时序编辑，但能满足 v1.0 的主流程
    """

    def __init__(self, cfg: RecorderConfig | None = None) -> None:
        self.cfg = cfg or RecorderConfig()
        self._lock = threading.Lock()
        self._recording = False
        self._hook = None
        self._kb: Any = None

        self._steps: list[MacroStep] = []
        self._pending_keys: set[str] = set()
        self._last_key_ts = 0.0
        self._last_step_ts = 0.0

        self._finalizer_thread: threading.Thread | None = None
        self._finalizer_stop = threading.Event()

        self._on_step: Callable[[MacroStep], None] | None = None
        self._on_key_down: Callable[[str], None] | None = None
        self._on_chord_preview: Callable[[str], None] | None = None

    def set_on_step(self, cb: Callable[[MacroStep], None] | None) -> None:
        self._on_step = cb

    def set_on_key_down(self, cb: Callable[[str], None] | None) -> None:
        self._on_key_down = cb

    def set_on_chord_preview(self, cb: Callable[[str], None] | None) -> None:
        self._on_chord_preview = cb

    @property
    def is_recording(self) -> bool:
        return self._recording

    def get_steps_snapshot(self) -> list[MacroStep]:
        with self._lock:
            return list(self._steps)

    def start(self) -> None:
        if self._recording:
            return

        kb = get_keyboard()
        self._kb = kb

        self._lock.acquire()
        try:
            self._steps = []
            self._pending_keys = set()
            self._last_key_ts = time.time()
            self._last_step_ts = self._last_key_ts
        finally:
            self._lock.release()

        self._finalizer_stop.clear()
        self._recording = True

        def _hook_handler(event) -> None:
            if not self._recording:
                return

            et_raw = getattr(event, "event_type", None)
            if et_raw is None:
                et = "down"
            else:
                et = str(et_raw).lower()
                if et not in ("down", "up"):
                    return

            key_name = normalize_key_name(getattr(event, "name", "") or "")
            if not key_name:
                return

            now = time.time()
            kb = self._kb

            if et == "up":
                with self._lock:
                    non_mods = {k for k in self._pending_keys if k not in MODIFIER_KEY_NAMES}
                    one_letter = len(non_mods) <= 1
                    trigger = (
                        key_name not in MODIFIER_KEY_NAMES
                        and key_name in self._pending_keys
                        and one_letter
                    )
                if trigger:
                    self._finalize_pending(force=False)
                    return
                with self._lock:
                    self._pending_keys.discard(key_name)
                    if self._pending_keys and self._pending_keys.issubset(MODIFIER_KEY_NAMES):
                        self._pending_keys.clear()
                return

            preview = ""
            with self._lock:
                self._pending_keys.add(key_name)
                if kb is not None:
                    merge_pressed_modifiers_into(self._pending_keys, kb)
                self._last_key_ts = now
                preview = build_combo(self._pending_keys)

            if self._on_key_down:
                try:
                    self._on_key_down(key_name)
                except Exception:
                    pass
            if self._on_chord_preview:
                try:
                    self._on_chord_preview(preview)
                except Exception:
                    pass

        self._hook = kb.hook(_hook_handler)

        self._finalizer_thread = threading.Thread(target=self._finalizer_loop, daemon=True)
        self._finalizer_thread.start()

    def stop(self) -> list[MacroStep]:
        if not self._recording:
            return self.get_steps_snapshot()

        self._recording = False
        try:
            if self._hook is not None and self._kb is not None:
                self._kb.unhook(self._hook)
        finally:
            self._hook = None
            self._kb = None

        self._finalizer_stop.set()
        if self._finalizer_thread and self._finalizer_thread.is_alive():
            self._finalizer_thread.join(timeout=1.0)

        # 最后落盘一个 pending combo（如果有）
        self._finalize_pending(force=True)
        return self.get_steps_snapshot()

    def _finalizer_loop(self) -> None:
        while not self._finalizer_stop.is_set():
            time.sleep(0.03)
            # 检查是否超出和弦窗口
            with self._lock:
                if not self._pending_keys:
                    continue
                now = time.time()
                elapsed_ms = (now - self._last_key_ts) * 1000
                if elapsed_ms < self.cfg.chord_window_ms:
                    continue

            self._finalize_pending(force=False)

    def _finalize_pending(self, force: bool) -> None:
        pending: set[str] = set()
        wait_ms = 0

        with self._lock:
            pending = set(self._pending_keys)
            if not pending:
                return
            self._pending_keys.clear()

            now = time.time()
            wait_ms = int((now - self._last_step_ts) * 1000)
            self._last_step_ts = now

        combo = build_combo(pending)
        if not combo:
            return

        new_steps: list[MacroStep] = []
        if force or wait_ms >= self.cfg.record_delay_threshold_ms:
            new_steps.append(MacroStep(type="delay", duration_ms=max(0, wait_ms)))
        new_steps.append(MacroStep(type="key", value={"combo": combo}, label=combo))

        with self._lock:
            self._steps.extend(new_steps)

        if self._on_chord_preview:
            try:
                self._on_chord_preview("")
            except Exception:
                pass

        if self._on_step:
            for s in new_steps:
                try:
                    self._on_step(s)
                except Exception:
                    pass

