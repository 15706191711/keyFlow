from __future__ import annotations

import threading
import time
from typing import Any, Callable

from keyflow.deps import get_keyboard
from keyflow.engine.recorder import DEFAULT_CHORD_WINDOW_MS
from keyflow.util_keys import (
    MODIFIER_KEY_NAMES,
    build_combo,
    merge_pressed_modifiers_into,
    normalize_key_name,
)


class ChordKeyListener:
    """
    仅用于「按真实键盘录入组合键」：
    与 MacroRecorder 相同和弦窗口，把短时间内按下的键合并为一条 combo（如 ctrl+tab）。
    回调可能在钩子线程触发，更新 UI 时请经 Qt 信号投递到主线程。
    """

    def __init__(
        self,
        *,
        chord_window_ms: int = DEFAULT_CHORD_WINDOW_MS,
        on_preview: Callable[[str], None] | None = None,
        on_chord: Callable[[str], None] | None = None,
    ) -> None:
        self._chord_ms = chord_window_ms
        self._on_preview = on_preview
        self._on_chord = on_chord
        self._lock = threading.Lock()
        self._active = False
        self._hook: Any = None
        self._kb: Any = None
        self._pending: set[str] = set()
        self._last_key_ts = 0.0
        self._finalizer_stop = threading.Event()
        self._finalizer_thread: threading.Thread | None = None
        self.last_combo: str = ""

    def start(self) -> None:
        kb = get_keyboard()
        self._kb = kb
        self._active = True
        self._finalizer_stop.clear()
        self.last_combo = ""
        with self._lock:
            self._pending.clear()
            self._last_key_ts = time.time()

        def _hook_handler(event: object) -> None:
            if not self._active:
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
                    non_mods = {k for k in self._pending if k not in MODIFIER_KEY_NAMES}
                    one_letter = len(non_mods) <= 1
                    trigger = (
                        key_name not in MODIFIER_KEY_NAMES
                        and key_name in self._pending
                        and one_letter
                    )
                if trigger:
                    self._emit_chord_from_pending()
                    return
                with self._lock:
                    self._pending.discard(key_name)
                    if self._pending and self._pending.issubset(MODIFIER_KEY_NAMES):
                        self._pending.clear()
                return

            preview = ""
            with self._lock:
                self._pending.add(key_name)
                if kb is not None:
                    merge_pressed_modifiers_into(self._pending, kb)
                self._last_key_ts = now
                preview = build_combo(self._pending)

            if self._on_preview:
                try:
                    self._on_preview(preview)
                except Exception:
                    pass

        self._hook = kb.hook(_hook_handler)
        self._finalizer_thread = threading.Thread(target=self._finalizer_loop, daemon=True)
        self._finalizer_thread.start()

    def _finalizer_loop(self) -> None:
        while not self._finalizer_stop.is_set():
            time.sleep(0.03)
            with self._lock:
                if not self._pending:
                    continue
                elapsed_ms = (time.time() - self._last_key_ts) * 1000
                if elapsed_ms < self._chord_ms:
                    continue

            self._emit_chord_from_pending()

    def _emit_chord_from_pending(self) -> None:
        with self._lock:
            pending = set(self._pending)
            if not pending:
                return
            self._pending.clear()

        combo = build_combo(pending)
        if not combo:
            return
        self.last_combo = combo
        if self._on_chord:
            try:
                self._on_chord(combo)
            except Exception:
                pass
        if self._on_preview:
            try:
                self._on_preview("")
            except Exception:
                pass

    def flush_pending(self) -> str:
        """
        立刻把当前仍按下的和弦合并（用于用户点「完成」时尚未超过和弦等待时间）。
        """
        with self._lock:
            if not self._pending:
                return self.last_combo
        self._emit_chord_from_pending()
        return self.last_combo

    def stop(self) -> None:
        self._active = False
        self._finalizer_stop.set()
        try:
            if self._hook is not None and self._kb is not None:
                self._kb.unhook(self._hook)
        finally:
            self._hook = None
            self._kb = None

        if self._finalizer_thread and self._finalizer_thread.is_alive():
            self._finalizer_thread.join(timeout=1.0)
