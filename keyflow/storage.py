from __future__ import annotations

import json
from pathlib import Path

from keyflow.models import AppSettings, Macro


class SettingsStore:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.base_dir / "settings.json"
        self.default_storage_dir = str((self.base_dir / "macros").resolve())

    def load(self) -> AppSettings:
        if not self.settings_path.exists():
            settings = AppSettings(storage_dir=self.default_storage_dir)
            self.save(settings)
            return settings

        data = json.loads(self.settings_path.read_text(encoding="utf-8"))
        settings = AppSettings.from_dict(data, self.default_storage_dir)
        Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
        return settings

    def save(self, settings: AppSettings) -> None:
        Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
        self.settings_path.write_text(
            json.dumps(settings.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


class MacroRepository:
    def __init__(self, storage_dir: str | Path) -> None:
        self.set_storage_dir(storage_dir)

    def set_storage_dir(self, storage_dir: str | Path) -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def list_macros(self) -> list[Macro]:
        macros: list[Macro] = []
        for path in sorted(self.storage_dir.glob("*.json")):
            try:
                macros.append(Macro.from_dict(json.loads(path.read_text(encoding="utf-8"))))
            except Exception:
                continue
        return macros

    def get_macro_path(self, macro: Macro) -> Path:
        safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in macro.name)
        safe_name = safe_name.strip("_") or macro.id
        return self.storage_dir / f"{safe_name}.{macro.id}.json"

    def save_macro(self, macro: Macro) -> Path:
        macro.touch()
        existing = self.find_existing_path(macro.id)
        target = existing or self.get_macro_path(macro)
        target.write_text(
            json.dumps(macro.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return target

    def delete_macro(self, macro_id: str) -> bool:
        """
        从宏库目录删除指定 id 的 JSON。返回是否至少删除到一个文件。
        """
        removed = False
        path = self.find_existing_path(macro_id)
        if path is not None and path.exists():
            path.unlink(missing_ok=True)
            removed = True
        # 兜底：文件名不符合 *.id.json 时仍能按内容匹配删掉
        for p in list(self.storage_dir.glob("*.json")):
            try:
                payload = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            if payload.get("id") != macro_id:
                continue
            if p.exists():
                p.unlink(missing_ok=True)
                removed = True
        return removed

    def find_existing_path(self, macro_id: str) -> Path | None:
        for path in self.storage_dir.glob(f"*.{macro_id}.json"):
            return path
        for path in self.storage_dir.glob("*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if payload.get("id") == macro_id:
                return path
        return None

    def import_macro(self, source_path: str | Path) -> Macro:
        data = json.loads(Path(source_path).read_text(encoding="utf-8"))
        macro = Macro.from_dict(data)
        self.save_macro(macro)
        return macro

    def export_macro(self, macro: Macro, target_path: str | Path) -> Path:
        target = Path(target_path)
        target.write_text(
            json.dumps(macro.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return target
