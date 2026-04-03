from __future__ import annotations

import threading
import time
from typing import Callable

from keyflow.deps import get_keyboard
from keyflow.models import Macro, MacroStep


class MacroExecutor:
    """
    宏执行器（v1.0 简化版）
    - 支持 `delay` 与 `key(combo)` 两类步骤
    - 支持宏层级的 loop：重复执行整个 steps 列表
    - 执行过程中可按全局紧急停止键中断（默认 `esc`）
    """

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        t = self._thread
        return bool(t and t.is_alive())

    def stop(self) -> None:
        self._stop_event.set()

    def run(
        self,
        macro: Macro,
        *,
        emergency_stop_key: str = "esc",
        on_progress: Callable[[str], None] | None = None,
    ) -> None:
        if self.is_running:
            return

        self._stop_event.clear()

        def _worker() -> None:
            try:
                kb = get_keyboard()
            except RuntimeError as e:
                if on_progress:
                    try:
                        on_progress(str(e))
                    except Exception:
                        pass
                return

            loop_count = macro.loop.count if macro.loop.enabled else 1
            for i in range(loop_count):
                if self._should_stop(kb, emergency_stop_key):
                    break
                if on_progress:
                    try:
                        on_progress(f"正在执行：第 {i+1}/{loop_count} 轮")
                    except Exception:
                        pass
                self._play_steps(kb, macro.steps, emergency_stop_key, on_progress=on_progress)
            if on_progress:
                try:
                    on_progress("执行结束")
                except Exception:
                    pass

        self._thread = threading.Thread(target=_worker, daemon=True)
        self._thread.start()

    def _should_stop(self, kb, emergency_stop_key: str) -> bool:
        if self._stop_event.is_set():
            return True
        try:
            return bool(emergency_stop_key) and kb.is_pressed(emergency_stop_key)
        except Exception:
            return False

    def _play_steps(
        self,
        kb,
        steps: list[MacroStep],
        emergency_stop_key: str,
        *,
        on_progress: Callable[[str], None] | None,
    ) -> None:
        for idx, step in enumerate(steps):
            if self._should_stop(kb, emergency_stop_key):
                break

            reps = max(1, int(getattr(step, "repeat_count", 1) or 1))

            if step.type == "delay":
                ms = int(step.duration_ms or 0)
                for _ in range(reps):
                    if self._should_stop(kb, emergency_stop_key):
                        break
                    if ms > 0:
                        self._sleep_interruptible(ms / 1000.0)
                continue

            if step.type == "key":
                combo = ""
                if isinstance(step.value, dict):
                    combo = step.value.get("combo", "")
                combo = combo or ""
                if combo:
                    for r in range(reps):
                        if self._should_stop(kb, emergency_stop_key):
                            break
                        if on_progress:
                            try:
                                msg = f"执行步骤 {idx+1}/{len(steps)}：{combo}"
                                if reps > 1:
                                    msg += f"（{r+1}/{reps}）"
                                on_progress(msg)
                            except Exception:
                                pass
                        try:
                            kb.send(combo, do_press=True, do_release=True)
                        except Exception:
                            pass
                continue

            # 未识别类型：忽略

    def _sleep_interruptible(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            if self._stop_event.is_set():
                return
            time.sleep(0.01)

