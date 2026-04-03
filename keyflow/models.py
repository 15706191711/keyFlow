from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4


def utc_now() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


@dataclass
class MacroStep:
    type: str
    value: Any = None
    duration_ms: int = 0
    label: str = ""
    repeat_count: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "value": self.value,
            "duration_ms": self.duration_ms,
            "label": self.label,
            "repeat_count": max(1, int(self.repeat_count or 1)),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MacroStep":
        return cls(
            type=data.get("type", "key"),
            value=data.get("value"),
            duration_ms=int(data.get("duration_ms", 0) or 0),
            label=data.get("label", ""),
            repeat_count=max(1, int(data.get("repeat_count", 1) or 1)),
        )


@dataclass
class TriggerConfig:
    type: str = "hotkey"
    value: str = ""
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "value": self.value,
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "TriggerConfig":
        data = data or {}
        return cls(
            type=data.get("type", "hotkey"),
            value=data.get("value", ""),
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class MacroLoop:
    enabled: bool = False
    count: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "count": self.count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "MacroLoop":
        data = data or {}
        return cls(
            enabled=bool(data.get("enabled", False)),
            count=max(1, int(data.get("count", 1) or 1)),
        )


@dataclass
class MacroStats:
    use_count: int = 0
    last_used_at: str = ""

    def mark_used(self) -> None:
        self.use_count += 1
        self.last_used_at = utc_now()

    def to_dict(self) -> dict[str, Any]:
        return {
            "use_count": self.use_count,
            "last_used_at": self.last_used_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "MacroStats":
        data = data or {}
        return cls(
            use_count=int(data.get("use_count", 0) or 0),
            last_used_at=data.get("last_used_at", ""),
        )


@dataclass
class Macro:
    id: str = field(default_factory=lambda: str(uuid4()))
    name: str = "未命名宏"
    description: str = ""
    category: str = "默认"
    steps: list[MacroStep] = field(default_factory=list)
    loop: MacroLoop = field(default_factory=MacroLoop)
    trigger: TriggerConfig = field(default_factory=TriggerConfig)
    stats: MacroStats = field(default_factory=MacroStats)
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)

    def touch(self) -> None:
        self.updated_at = utc_now()

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "steps": [step.to_dict() for step in self.steps],
            "loop": self.loop.to_dict(),
            "trigger": self.trigger.to_dict(),
            "stats": self.stats.to_dict(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Macro":
        return cls(
            id=data.get("id", str(uuid4())),
            name=data.get("name", "未命名宏"),
            description=data.get("description", ""),
            category=data.get("category", "默认"),
            steps=[MacroStep.from_dict(item) for item in data.get("steps", [])],
            loop=MacroLoop.from_dict(data.get("loop")),
            trigger=TriggerConfig.from_dict(data.get("trigger")),
            stats=MacroStats.from_dict(data.get("stats")),
            created_at=data.get("created_at", utc_now()),
            updated_at=data.get("updated_at", utc_now()),
        )


@dataclass
class AppSettings:
    storage_dir: str
    emergency_stop_key: str = "esc"
    theme: str = "system"

    def to_dict(self) -> dict[str, Any]:
        return {
            "storage_dir": self.storage_dir,
            "emergency_stop_key": self.emergency_stop_key,
            "theme": self.theme,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], default_storage_dir: str) -> "AppSettings":
        return cls(
            storage_dir=data.get("storage_dir", default_storage_dir),
            emergency_stop_key=data.get("emergency_stop_key", "esc"),
            theme=data.get("theme", "system"),
        )
