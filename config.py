"""全局常量与默认配置。

集中管理默认值、路径、范围限制等，供 storage / services / views 共享。
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field, asdict
from typing import Any, Dict


def _resolve_app_root() -> str:
    """获取程序根目录。

    打包后（PyInstaller frozen）使用 exe 所在目录，
    使 config.json / invalid_proxies.txt 生成在 exe 旁边，
    而非临时解包目录 _MEIxxxx 中。
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


# 程序根目录（所有持久化文件均放在此处）
APP_ROOT: str = _resolve_app_root()
CONFIG_FILE: str = os.path.join(APP_ROOT, "config.json")
INVALID_PROXIES_FILE: str = os.path.join(APP_ROOT, "invalid_proxies.txt")

# 应用版本号：发布时仅需在此处更新。
APP_VERSION: str = "v1.0.3"


# 默认配置值
DEFAULT_TEST_URL: str = "http://httpbin.org/get"
DEFAULT_CHECK_INTERVAL: int = 30  # 秒
DEFAULT_AUTO_CHECK: bool = False
DEFAULT_API_FETCH_URL: str = ""  # 代理提取地址

# 检测周期范围
MIN_CHECK_INTERVAL: int = 5
MAX_CHECK_INTERVAL: int = 3600

# 检测引擎默认参数
DEFAULT_TIMEOUT: int = 8  # 单个代理请求超时秒数
DEFAULT_CONCURRENCY: int = 20  # 并发检测数

# API 提取默认超时
DEFAULT_FETCH_TIMEOUT: int = 15

# 连续全失败告警阈值
FAIL_WARN_ROUNDS: int = 3


@dataclass
class AppConfig:
    """应用配置数据结构。

    与 config.json 一一对应，便于类型安全地传递与序列化。
    """

    test_url: str = DEFAULT_TEST_URL
    check_interval: int = DEFAULT_CHECK_INTERVAL
    auto_check: bool = DEFAULT_AUTO_CHECK
    api_fetch_url: str = DEFAULT_API_FETCH_URL  # 代理提取地址

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppConfig":
        """从字典构造配置；字段缺失或类型错误时使用默认值。"""
        cfg = cls()
        if not isinstance(data, dict):
            return cfg
        # test_url
        url = data.get("test_url")
        if isinstance(url, str) and url:
            cfg.test_url = url
        # check_interval
        iv = data.get("check_interval")
        if isinstance(iv, int) and not isinstance(iv, bool):
            cfg.check_interval = clamp_interval(iv)
        # auto_check
        ac = data.get("auto_check")
        if isinstance(ac, bool):
            cfg.auto_check = ac
        # api_fetch_url
        api = data.get("api_fetch_url")
        if isinstance(api, str):
            cfg.api_fetch_url = api
        return cfg


def clamp_interval(value: int) -> int:
    """将周期限制在合法范围内。"""
    try:
        v = int(value)
    except (TypeError, ValueError):
        return DEFAULT_CHECK_INTERVAL
    if v < MIN_CHECK_INTERVAL:
        return MIN_CHECK_INTERVAL
    if v > MAX_CHECK_INTERVAL:
        return MAX_CHECK_INTERVAL
    return v
