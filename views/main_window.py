"""主窗口：双栏布局 + 顶栏控制 + 状态栏 + 日志区。

组装 ProxyController 与各视图组件，连接信号/槽。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from config import APP_VERSION, MIN_CHECK_INTERVAL, MAX_CHECK_INTERVAL
from controllers import ProxyController
from models import ProxyModel
from .log_widget import LogWidget
from .proxy_list_view import ProxyTableView


class MainWindow(QMainWindow):
    """应用主窗口。"""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"代理IP定时检测工具 v{APP_VERSION}")
        self.resize(1000, 700)

        self.controller = ProxyController(self)

        # ---------- 构建界面 ----------
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)

        root.addLayout(self._build_top_bar())
        root.addWidget(self._build_lists_area(), stretch=1)
        root.addWidget(self._build_log_area(), stretch=0)

        # 状态栏
        self.status = QStatusBar(self)
        self.setStatusBar(self.status)
        self.lbl_active_count = QLabel("有效: 0")
        self.lbl_invalid_count = QLabel("无效: 0")
        self.lbl_run_state = QLabel("检测状态：已停止")
        self.status.addWidget(self.lbl_active_count)
        self.status.addWidget(self.lbl_invalid_count)
        self.status.addPermanentWidget(self.lbl_run_state)

        # ---------- 连接信号 ----------
        self._connect_signals()

        # ---------- 还原配置 ----------
        self._restore_config_to_ui()

        # 启动日志
        self.log.append_log(f"[启动] 程序启动，加载配置成功。")

    # ==================== 顶栏 ====================
    def _build_top_bar(self) -> QVBoxLayout:
        layout = QVBoxLayout()
        layout.setSpacing(6)

        # 第一行：代理提取地址 + 提取 + 导入
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("🔍 代理提取地址:"))
        self.edt_api = QLineEdit()
        self.edt_api.setPlaceholderText("http://api3.ydaili.cn/...")
        row1.addWidget(self.edt_api, stretch=1)
        self.btn_fetch = QPushButton("提取代理")
        self.btn_fetch.clicked.connect(self._on_fetch)
        row1.addWidget(self.btn_fetch)
        self.btn_import = QPushButton("📂 导入文件")
        self.btn_import.clicked.connect(self._on_import_file)
        row1.addWidget(self.btn_import)
        layout.addLayout(row1)

        # 第二行：检测目标URL + 周期 + 应用周期
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("🎯 检测目标URL:"))
        self.edt_test_url = QLineEdit()
        row2.addWidget(self.edt_test_url, stretch=1)
        row2.addWidget(QLabel("⏱ 周期(秒):"))
        self.spn_interval = QSpinBox()
        self.spn_interval.setRange(MIN_CHECK_INTERVAL, MAX_CHECK_INTERVAL)
        self.spn_interval.setValue(30)
        self.spn_interval.setSuffix(" s")
        row2.addWidget(self.spn_interval)
        self.btn_apply_interval = QPushButton("✔ 应用周期")
        self.btn_apply_interval.clicked.connect(self._on_apply_interval)
        row2.addWidget(self.btn_apply_interval)
        layout.addLayout(row2)

        # 第三行：单代理检测 + 自动检测 + 立即检测全部
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("✏️ 单代理检测:"))
        self.edt_single = QLineEdit()
        self.edt_single.setPlaceholderText("192.168.1.1:8080")
        self.edt_single.returnPressed.connect(self._on_check_single)
        row3.addWidget(self.edt_single, stretch=1)
        self.btn_check_single = QPushButton("检测")
        self.btn_check_single.clicked.connect(self._on_check_single)
        row3.addWidget(self.btn_check_single)

        self.chk_auto = QCheckBox("☑ 自动检测")
        self.chk_auto.toggled.connect(self._on_auto_toggled)
        row3.addWidget(self.chk_auto)

        self.lbl_state_dot = QLabel("○ 已停止")
        row3.addWidget(self.lbl_state_dot)

        self.btn_check_all = QPushButton("立即检测全部")
        self.btn_check_all.clicked.connect(self._on_check_all)
        row3.addWidget(self.btn_check_all)
        layout.addLayout(row3)

        return layout

    # ==================== 列表区 ====================
    def _build_lists_area(self) -> QWidget:
        splitter = QSplitter(Qt.Horizontal)

        # 左侧
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.addWidget(QLabel("✅ 有效代理 (Active)"))
        self.left_view = ProxyTableView(side="active")
        self.left_view.setModel(self.controller.active_model)
        self.left_view.check_selected.connect(self._on_left_check_selected)
        self.left_view.remove_selected.connect(self._on_left_remove_selected)
        lv.addWidget(self.left_view, stretch=1)
        splitter.addWidget(left)

        # 右侧
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.addWidget(QLabel("❌ 失效代理 (Invalid)"))
        self.right_view = ProxyTableView(side="invalid")
        self.right_view.setModel(self.controller.invalid_model)
        self.right_view.remove_selected.connect(self._on_right_remove_selected)
        self.right_view.export_selected.connect(self._on_right_export_selected)
        rv.addWidget(self.right_view, stretch=1)

        # 右侧底部按钮：清空列表
        btn_row = QHBoxLayout()
        self.btn_clear_invalid = QPushButton("清空列表")
        self.btn_clear_invalid.clicked.connect(self._on_clear_invalid)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_clear_invalid)
        rv.addLayout(btn_row)

        splitter.addWidget(right)
        splitter.setSizes([500, 500])
        return splitter

    # ==================== 日志区 ====================
    def _build_log_area(self) -> QWidget:
        frame = QFrame()
        frame.setFrameShape(QFrame.StyledPanel)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(4, 4, 4, 4)
        self.log = LogWidget(frame)
        lay.addWidget(self.log)
        frame.setMaximumHeight(180)
        return frame

    # ==================== 信号连接 ====================
    def _connect_signals(self) -> None:
        c = self.controller
        c.log_appended.connect(self.log.append_log)
        c.error_logged.connect(self.log.append_error)
        c.status_changed.connect(self.lbl_run_state.setText)
        c.auto_state_changed.connect(self._on_auto_state_changed)
        c.proxy_counts_changed.connect(self._on_counts_changed)
        c.info_message.connect(self._show_info)

        # 编辑框失去焦点时保存配置
        self.edt_api.editingFinished.connect(self._on_api_fetch_url_changed)
        self.edt_test_url.editingFinished.connect(self._on_test_url_changed)

    # ==================== 还原配置 ====================
    def _restore_config_to_ui(self) -> None:
        cfg = self.controller.get_config()
        # 还原代理提取地址
        if cfg.api_fetch_url:
            self.edt_api.setText(cfg.api_fetch_url)
        self.edt_test_url.setText(cfg.test_url)
        self.spn_interval.setValue(cfg.check_interval)
        # 若配置中 auto_check=True，则按配置启动
        if cfg.auto_check:
            self.chk_auto.setChecked(True)

    # ==================== 事件处理 ====================
    def _on_fetch(self) -> None:
        url = self.edt_api.text().strip()
        if not url:
            self._show_info("提示", "请输入 API 提取地址")
            return
        self.controller.fetch_from_api(url)

    def _on_import_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择代理文件", "", "文本文件 (*.txt);;所有文件 (*.*)"
        )
        if path:
            self.controller.import_from_file(path)

    def _on_check_single(self) -> None:
        addr = self.edt_single.text().strip()
        self.controller.check_single(addr)

    def _on_check_all(self) -> None:
        self.controller.check_all_manual()

    def _on_api_fetch_url_changed(self) -> None:
        url = self.edt_api.text().strip()
        self.controller.config.api_fetch_url = url
        self.controller.save_config()

    def _on_auto_toggled(self, checked: bool) -> None:
        # 联动：禁用所有手动检测按钮
        self.btn_check_all.setEnabled(not checked)
        self.btn_check_single.setEnabled(not checked)
        self.controller.set_auto_check(checked)
        # 持久化 auto_check 状态
        self.controller.config.auto_check = checked
        self.controller.save_config()

    @Slot(bool)
    def _on_auto_state_changed(self, running: bool) -> None:
        if running:
            self.lbl_state_dot.setText("● 运行中")
            self.lbl_state_dot.setStyleSheet("color: #27ae60; font-weight: bold;")
        else:
            self.lbl_state_dot.setText("○ 已停止")
            self.lbl_state_dot.setStyleSheet("color: #7f8c8d; font-weight: bold;")
            # 复选框与状态保持一致
            if self.chk_auto.isChecked():
                self.chk_auto.blockSignals(True)
                self.chk_auto.setChecked(False)
                self.chk_auto.blockSignals(False)
            self.btn_check_all.setEnabled(True)
            self.btn_check_single.setEnabled(True)

    def _on_apply_interval(self) -> None:
        v = self.spn_interval.value()
        self.controller.set_check_interval(v)

    def _on_test_url_changed(self) -> None:
        url = self.edt_test_url.text().strip()
        if url:
            self.controller.set_test_url(url)

    @Slot(int, int)
    def _on_counts_changed(self, active_n: int, invalid_n: int) -> None:
        self.lbl_active_count.setText(f"有效: {active_n}")
        self.lbl_invalid_count.setText(f"无效: {invalid_n}")

    @Slot(str, str)
    def _show_info(self, title: str, content: str) -> None:
        QMessageBox.information(self, title, content)

    # 左侧右键：立即检测选中
    def _on_left_check_selected(self, addrs) -> None:
        # 对选中项逐个检测（仅输出日志）
        for a in addrs:
            self.controller.check_single(a)

    def _on_left_remove_selected(self, addrs) -> None:
        self.controller.remove_active(list(addrs))

    def _on_right_remove_selected(self, addrs) -> None:
        self.controller.remove_invalid(list(addrs))

    def _on_right_export_selected(self, addrs) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "导出无效代理", "invalid_export.txt", "文本文件 (*.txt)"
        )
        if path:
            self.controller.export_invalid(list(addrs), path)

    def _on_clear_invalid(self) -> None:
        btn = QMessageBox.question(
            self,
            "清空无效列表",
            "是否同步删除磁盘文件内容？\n（是=清界面+删文件，否=仅清界面）",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
        )
        if btn == QMessageBox.Yes:
            self.controller.clear_invalid(also_clear_file=True)
        elif btn == QMessageBox.No:
            self.controller.clear_invalid(also_clear_file=False)

    # ==================== 关闭事件 ====================
    def closeEvent(self, event) -> None:  # noqa: N802
        try:
            # 保存当前 UI 配置
            self.controller.config.api_fetch_url = self.edt_api.text().strip()
            self.controller.config.test_url = self.edt_test_url.text().strip() or self.controller.config.test_url
            self.controller.config.check_interval = self.spn_interval.value()
            self.controller.config.auto_check = self.chk_auto.isChecked()
            self.controller.save_config()
            # 停止调度（异步，尽量在关闭前等待）
            if self.controller.scheduler.is_running:
                self.controller._stop_auto()  # 触发协程，qasync 会在退出时清理
        except Exception:
            pass
        event.accept()
