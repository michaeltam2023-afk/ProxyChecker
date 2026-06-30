"""代理控制器：连接 UI 与 services/storage。

职责：
- 持有 ProxyModel（有效/无效）、检测引擎、调度器、导入器、存储器。
- 提供 UI 可调用的方法（同步入口 → 内部调度协程）。
- 通过 Qt 信号把业务结果/日志/状态变化通知 UI。

所有异步任务均在 qasync 事件循环上以协程运行，不创建任何线程。
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, Signal

from config import AppConfig, clamp_interval, DEFAULT_TEST_URL, MIN_CHECK_INTERVAL, MAX_CHECK_INTERVAL
from models import ProxyItem, ProxyModel
from services import ProxyCheckerEngine, ProxyImporter, ProxyScheduler
from storage import ConfigStorage, InvalidStorage
from utils import format_time, run_coro


class ProxyController(QObject):
    """主控制器。"""

    # ---------- 对 UI 的信号 ----------
    log_appended = Signal(str)            # 普通日志（含时间戳前缀，纯文本）
    error_logged = Signal(str)            # 错误日志（UI 可标红）
    status_changed = Signal(str)          # 状态栏文本
    auto_state_changed = Signal(bool)     # 自动检测运行状态
    proxy_counts_changed = Signal(int, int)  # (有效数, 无效数)
    info_message = Signal(str, str)       # (标题, 内容) 弹窗提示

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)

        # 模型
        self.active_model = ProxyModel(self)
        self.invalid_model = ProxyModel(self)

        # 存储
        self.config_storage = ConfigStorage()
        self.invalid_storage = InvalidStorage()

        # 配置
        self.config: AppConfig = self.config_storage.load()

        # 业务服务
        self.engine = ProxyCheckerEngine(
            test_url=self.config.test_url,
        )
        self.importer = ProxyImporter()
        self.scheduler = ProxyScheduler(self.engine)
        self.scheduler.set_interval(self.config.check_interval)
        self.scheduler.set_source_provider(self._get_active_proxies)
        self.scheduler.set_callbacks(
            on_round_start=self._on_round_start,
            on_round_end=self._on_round_end,
            on_log=self._on_sched_log,
            on_error=self._on_sched_error,
            on_stopped=self._on_sched_stopped,
        )

        # 启动时加载无效代理
        self._load_invalid_from_disk()

    # ---------- 启动加载 ----------
    def _load_invalid_from_disk(self) -> None:
        items = self.invalid_storage.load()
        if items:
            self.invalid_model.add_items(items)
            self._emit_counts()
            self._log(f"从磁盘加载 {len(items)} 个无效代理")

    # ---------- 去重导入 ----------
    def import_addrs(self, addrs: List[str]) -> int:
        """导入一组 ip:port，全局去重（左右两侧），返回实际新增数。"""
        items: List[ProxyItem] = []
        for a in addrs:
            a = (a or "").strip()
            if not a:
                continue
            item = ProxyItem.from_addr(a)
            if item is not None:
                items.append(item)
        return self.import_items(items)

    def import_items(self, items: List[ProxyItem]) -> int:
        """导入一组 ProxyItem，全局去重（左右两侧），返回实际新增数。"""
        added = 0
        new_items: List[ProxyItem] = []
        for item in items:
            if item is None:
                continue
            if self.active_model.contains(item) or self.invalid_model.contains(item):
                self._log(f"已跳过重复代理：{item.addr}")
                continue
            new_items.append(item)
        if new_items:
            skipped = self.active_model.add_items(new_items)
            added = len(new_items) - len(skipped)
            for s in skipped:
                self._log(f"已跳过重复代理：{s}")
        self._emit_counts()
        return added

    # ---------- API 提取（异步） ----------
    def fetch_from_api(self, api_url: str) -> None:
        """UI 触发：从 API 提取代理。"""
        run_coro(self._fetch_from_api_async(api_url))

    async def _fetch_from_api_async(self, api_url: str) -> None:
        try:
            items = await self.importer.fetch_from_api(api_url)
        except Exception as e:
            msg = str(e)
            self._log(f"提取失败：{msg}", error=True)
            self.info_message.emit("提取失败", msg)
            return
        added = self.import_items(items)
        self._log(f"API 提取完成：共 {len(items)} 条，新增 {added} 条")

    # ---------- 文件导入 ----------
    def import_from_file(self, file_path: str) -> None:
        """UI 触发：从本地文件导入。"""
        try:
            items = self.importer.parse_file(file_path)
        except Exception as e:
            self._log(f"文件导入失败：{e}", error=True)
            self.info_message.emit("导入失败", f"文件导入失败\n{e}")
            return
        added = self.import_items(items)
        self._log(f"文件导入完成：共 {len(items)} 条，新增 {added} 条")

    # ---------- 单代理手动检测 ----------
    def check_single(self, addr: str) -> None:
        """UI 触发：手动检测单个代理，结果仅输出日志。"""
        addr = (addr or "").strip()
        item = ProxyItem.from_addr(addr)
        if item is None:
            self.info_message.emit("格式错误", "请输入正确格式：ip:port")
            return
        run_coro(self._check_single_async(item))

    async def _check_single_async(self, item: ProxyItem) -> None:
        ok, reason = await self.engine.check_single_detail(item.ip, item.port)
        result = "有效" if ok else "无效"
        self._log(f"手动检测 {item.addr} → {result} ({reason})")

    # ---------- 手动全量检测 ----------
    def check_all_manual(self) -> None:
        """UI 触发：手动执行一次全量检测（自动检测关闭时可用）。"""
        proxies = self._get_active_proxies()
        if not proxies:
            self._log("有效代理列表为空，无需检测")
            return
        run_coro(self._check_all_manual_async(proxies))

    async def _check_all_manual_async(self, proxies: List[Tuple[str, int]]) -> None:
        self._log(f"开始手动全量检测 {len(proxies)} 个代理 ...")
        results = await self.scheduler.run_once(proxies)
        self._apply_results(results)
        valid_n = sum(1 for ok, _ in results.values() if ok)
        invalid_n = len(results) - valid_n
        self._log(f"手动全量检测完成：有效 {valid_n}，无效 {invalid_n}")

    # ---------- 自动检测控制 ----------
    def set_auto_check(self, enabled: bool) -> None:
        """UI 触发：开启/关闭自动检测。"""
        if enabled:
            self._start_auto()
        else:
            self._stop_auto()

    def _start_auto(self) -> None:
        if self.scheduler.is_running:
            return
        self.scheduler.set_interval(self.config.check_interval)
        self.scheduler.start()
        self.auto_state_changed.emit(True)
        self._update_status()
        self._log(f"自动检测已启动（周期 {self.config.check_interval} 秒）")

    def _stop_auto(self) -> None:
        if not self.scheduler.is_running:
            self.auto_state_changed.emit(False)
            return
        self._log("正在停止自动检测，等待当前轮次完成 ...")
        run_coro(self._stop_auto_async())

    async def _stop_auto_async(self) -> None:
        await self.scheduler.stop()
        # on_stopped 回调会处理状态更新

    def _on_sched_stopped(self) -> None:
        self.auto_state_changed.emit(False)
        self._update_status()
        self._log("自动检测已停止")

    # ---------- 调度回调 ----------
    def _on_round_start(self) -> None:
        self._update_status()

    def _on_round_end(self, results: Dict[Tuple[str, int], Tuple[bool, str]]) -> None:
        self._apply_results(results)
        valid_n = sum(1 for ok, _ in results.values() if ok)
        invalid_n = len(results) - valid_n
        self._log(f"本轮检测完成：有效 {valid_n}，无效 {invalid_n}")

    def _on_sched_log(self, msg: str) -> None:
        self._log(msg)

    def _on_sched_error(self, msg: str) -> None:
        self._log(msg, error=True)

    # ---------- 结果应用：迁移失效代理 ----------
    def _apply_results(self, results: Dict[Tuple[str, int], Tuple[bool, str]]) -> None:
        invalid_addrs: List[str] = []
        invalid_items: List[ProxyItem] = []
        # 先找到有效池中的原始条目，然后标记失效
        active_items_map = {it.addr: it for it in self.active_model.get_items()}
        for (ip, port), (ok, _reason) in results.items():
            if not ok:
                addr = f"{ip}:{port}"
                invalid_addrs.append(addr)
                # 优先使用已有条目（保留 obtained_at 和 expire_time）
                item = active_items_map.get(addr)
                if item is None:
                    item = ProxyItem.from_addr(addr)
                if item is not None:
                    item.invalidate()  # 设置 invalidated_at = now()
                    invalid_items.append(item)
        if not invalid_addrs:
            return
        # 1) 从有效列表移除
        self.active_model.remove_addrs(invalid_addrs)
        # 2) 加入无效列表（模型去重）
        self.invalid_model.add_items(invalid_items)
        # 3) 持久化（增量去重）
        newly = self.invalid_storage.add_many(invalid_items)
        if newly:
            self._log(f"新增 {len(newly)} 个无效代理已写入磁盘")
        self._emit_counts()

    # ---------- 配置 ----------
    def set_test_url(self, url: str) -> None:
        url = (url or "").strip()
        if not url:
            return
        self.config.test_url = url
        self.engine.set_test_url(url)
        self.config_storage.save(self.config)
        self._log(f"检测目标 URL 已更新：{url}")

    def set_check_interval(self, interval: int) -> None:
        interval = clamp_interval(interval)
        self.config.check_interval = interval
        self.scheduler.set_interval(interval)
        self.config_storage.save(self.config)
        self._log(f"检测周期已更新：{interval} 秒")

    def get_config(self) -> AppConfig:
        return self.config

    def save_config(self) -> None:
        """关闭时调用，持久化当前配置。"""
        self.config_storage.save(self.config)

    # ---------- 列表操作 ----------
    def remove_active(self, addrs: List[str]) -> None:
        self.active_model.remove_addrs(addrs)
        self._emit_counts()
        self._log(f"已从有效列表移除 {len(addrs)} 个代理")

    def remove_invalid(self, addrs: List[str]) -> None:
        self.invalid_model.remove_addrs(addrs)
        self._emit_counts()
        self._log(f"已从无效列表删除 {len(addrs)} 个代理")

    def clear_invalid(self, also_clear_file: bool) -> None:
        n = len(self.invalid_model)
        self.invalid_model.clear()
        if also_clear_file:
            self.invalid_storage.clear_file()
            self._log(f"已清空无效列表（{n} 个）并同步删除文件内容")
        else:
            self._log(f"已清空无效列表（{n} 个），磁盘文件保留")
        self._emit_counts()

    def export_invalid(self, addrs: List[str], file_path: str) -> None:
        """导出选中的无效代理到文件。"""
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                for a in addrs:
                    f.write(a + "\n")
            self._log(f"已导出 {len(addrs)} 个无效代理到 {file_path}")
        except OSError as e:
            self._log(f"导出失败：{e}", error=True)
            self.info_message.emit("导出失败", str(e))

    # ---------- 辅助 ----------
    def _get_active_proxies(self) -> List[Tuple[str, int]]:
        return [(it.ip, it.port) for it in self.active_model.get_items()]

    def _emit_counts(self) -> None:
        self.proxy_counts_changed.emit(len(self.active_model), len(self.invalid_model))

    def _update_status(self) -> None:
        if self.scheduler.is_running:
            self.status_changed.emit("检测状态：自动运行中")
        else:
            self.status_changed.emit("检测状态：已停止")

    def _log(self, msg: str, error: bool = False) -> None:
        line = f"[{format_time()}] {msg}"
        if error:
            self.error_logged.emit(line)
        else:
            self.log_appended.emit(line)