"""config.json 读写封装。

损坏时回退默认值并覆盖写入，确保配置始终可用。
"""
from __future__ import annotations

import json
import os
from typing import Optional

from config import AppConfig, CONFIG_FILE


class ConfigStorage:
    """配置文件读写器。

    所有方法均为同步：config.json 体积小、读写瞬时完成，不会阻塞界面。
    """

    def __init__(self, path: str = CONFIG_FILE) -> None:
        self._path = path

    @property
    def path(self) -> str:
        return self._path

    def load(self) -> AppConfig:
        """读取配置；若文件缺失/损坏则使用默认值并覆盖写入。"""
        if not os.path.exists(self._path):
            cfg = AppConfig()
            self._save_sync(cfg)
            return cfg
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            # 损坏：回退默认并覆盖
            cfg = AppConfig()
            try:
                self._save_sync(cfg)
            except OSError:
                pass
            return cfg
        cfg = AppConfig.from_dict(data)
        return cfg

    def save(self, cfg: AppConfig) -> bool:
        """保存配置；成功返回 True。"""
        return self._save_sync(cfg)

    def _save_sync(self, cfg: AppConfig) -> bool:
        try:
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(cfg.to_dict(), f, ensure_ascii=False, indent=2)
            os.replace(tmp, self._path)
            return True
        except OSError:
            return False

    def update(self, **kwargs) -> AppConfig:
        """读取-修改-写回，返回新配置。"""
        cfg = self.load()
        for k, v in kwargs.items():
            if k == "test_url" and isinstance(v, str) and v:
                cfg.test_url = v
            elif k == "check_interval" and isinstance(v, int) and not isinstance(v, bool):
                from config import clamp_interval

                cfg.check_interval = clamp_interval(v)
            elif k == "auto_check" and isinstance(v, bool):
                cfg.auto_check = v
        self.save(cfg)
        return cfg