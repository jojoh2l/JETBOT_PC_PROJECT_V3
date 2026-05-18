from __future__ import annotations

import csv
import threading
from dataclasses import fields
from pathlib import Path
from typing import Any

from .messages import TuningConfig


class CsvConfigStore:
    """Simple key/value CSV store for dashboard tuning values."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self) -> TuningConfig:
        config = TuningConfig()
        if not self.path.exists():
            self.save(config)
            return config

        valid_keys = {field.name for field in fields(TuningConfig)}
        with self.path.open(newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                key = row.get("key", "")
                value = row.get("value", "")
                if key in valid_keys:
                    current = getattr(config, key)
                    setattr(config, key, self.parse_value(value, current))
        return config

    def save(self, config: TuningConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=["key", "value", "type", "description"])
            writer.writeheader()
            for key, value in config.to_dict().items():
                writer.writerow(
                    {
                        "key": key,
                        "value": self.format_value(value),
                        "type": type(value).__name__,
                        "description": "",
                    }
                )

    def parse_value(self, value: str, default: Any) -> Any:
        if isinstance(default, bool):
            return value.strip().lower() in {"1", "true", "yes", "on"}
        if isinstance(default, int) and not isinstance(default, bool):
            return int(float(value))
        if isinstance(default, float):
            return float(value)
        return value

    def format_value(self, value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value)


class ConfigManager:
    """Thread-safe config manager shared by runtime and dashboard."""

    def __init__(self, store: CsvConfigStore):
        self.store = store
        self._lock = threading.Lock()
        self._config = store.load()

    def snapshot(self) -> TuningConfig:
        with self._lock:
            return TuningConfig(**self._config.to_dict())

    def update(self, values: dict[str, Any], save: bool = True) -> TuningConfig:
        with self._lock:
            current = self._config.to_dict()
            for key, value in values.items():
                if key not in current:
                    continue
                parsed = self.store.parse_value(str(value), current[key])
                setattr(self._config, key, parsed)
            if save:
                self.store.save(self._config)
            return TuningConfig(**self._config.to_dict())

