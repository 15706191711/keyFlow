from __future__ import annotations

import threading
from typing import Callable

from keyflow.deps import get_keyboard
from keyflow.models import Macro
from keyflow.util_keys import normalize_hotkey


class HotkeyService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hooks: dict[str, int] = {}
        self._callback: Callable[[str], None] | None = None

    def start(self, on_trigger: Callable[[str], None]) -> None:
        self._callback = on_trigger

    def stop(self) -> None:
        with self._lock:
            items = list(self._hooks.items())
            self._hooks.clear()
        if not items:
            return
        try:
            keyboard = get_keyboard()
        except RuntimeError:
            return
        for _, hook_id in items:
            try:
                keyboard.remove_hotkey(hook_id)
            except Exception:
                pass

    def bind(self, macro: Macro) -> None:
        if macro.trigger.type != "hotkey":
            return
        if not macro.trigger.enabled:
            return
        if not macro.trigger.value:
            return

        hotkey = normalize_hotkey(macro.trigger.value)
        if not hotkey:
            return

        try:
            keyboard = get_keyboard()
        except RuntimeError:
            return

        self.unbind(macro.id)

        def _handler() -> None:
            if not self._callback:
                return
            try:
                self._callback(macro.id)
            except Exception:
                pass

        with self._lock:
            hk_id = keyboard.add_hotkey(hotkey, _handler, suppress=False, trigger_on_release=False)
            self._hooks[macro.id] = hk_id

    def unbind(self, macro_id: str) -> None:
        with self._lock:
            hk_id = self._hooks.pop(macro_id, None)
        if hk_id is None:
            return
        try:
            keyboard = get_keyboard()
        except RuntimeError:
            return
        try:
            keyboard.remove_hotkey(hk_id)
        except Exception:
            pass
