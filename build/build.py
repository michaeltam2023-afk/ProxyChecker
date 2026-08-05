#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""一键打包脚本。

功能：
1. 自动安装打包依赖（PyInstaller、Pillow）。
2. 将 build/icon.jpg 转换为多尺寸 icon.ico（同时保留一份 .ico）。
3. 使用 PyInstaller 打包为单文件 exe，不打包配置文件
   （程序运行时会在 exe 旁自动生成 config.json / invalid_proxies.txt）。
4. 打包结果输出到 build/dist 目录。

使用方法：
    python build/build.py

依赖：无（脚本会自动安装所需依赖）。
"""
from __future__ import annotations

import os
import subprocess
import sys

# ==================== 路径常量 ====================
# 脚本所在目录：build/
BUILD_DIR = os.path.dirname(os.path.abspath(__file__))
# 项目根目录：脚本上一级
PROJECT_ROOT = os.path.dirname(BUILD_DIR)
# 入口脚本
ENTRY_SCRIPT = os.path.join(PROJECT_ROOT, "main.py")
# 图标源文件
ICON_JPG = os.path.join(BUILD_DIR, "icon.jpg")
ICON_ICO = os.path.join(BUILD_DIR, "icon.ico")
# 打包输出目录
DIST_DIR = os.path.join(BUILD_DIR, "dist")
WORK_DIR = os.path.join(BUILD_DIR, "work")


# ==================== 工具函数 ====================
def ensure_pip() -> None:
    """确保 pip 可用。"""
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "--version"])
    except subprocess.CalledProcessError:
        print("[错误] pip 不可用，请先安装 pip。")
        sys.exit(1)


def ensure_package(package: str, import_name: str | None = None) -> None:
    """确保指定的 Python 包已安装，缺失则自动安装。"""
    import_name = import_name or package
    try:
        __import__(import_name)
        print(f"[OK] {package} 已安装。")
    except ImportError:
        print(f"[安装] 正在安装 {package} ...")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--upgrade", package]
        )


def ensure_runtime_dependencies() -> None:
    """确保应用运行依赖存在，避免生成缺少 Qt 运行库的可执行文件。"""
    dependencies = [
        ("PySide6>=6.6.0", "PySide6"),
        ("qasync>=0.27.0", "qasync"),
        ("aiohttp>=3.9.0", "aiohttp"),
    ]
    for package, import_name in dependencies:
        ensure_package(package, import_name)


def convert_icon() -> None:
    """将 icon.jpg 转换为多尺寸 icon.ico，并保留 .ico 文件。"""
    if not os.path.exists(ICON_JPG):
        print(f"[错误] 图标源文件不存在：{ICON_JPG}")
        sys.exit(1)

    from PIL import Image

    print(f"[图标] 正在转换 {ICON_JPG} -> {ICON_ICO}")
    img = Image.open(ICON_JPG)
    # 转为 RGBA 以保证 ico 兼容性
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    # 生成多尺寸 ico，兼容不同显示场景
    sizes = [(256, 256), (128, 128), (96, 96), (64, 64), (48, 48), (32, 32), (16, 16)]
    img.save(ICON_ICO, format="ICO", sizes=sizes)
    print(f"[OK] 已生成 ico 文件：{ICON_ICO}")


def run_pyinstaller() -> None:
    """调用 PyInstaller 进行打包。"""
    print("=" * 60)
    print("[打包] 开始执行 PyInstaller ...")
    print("=" * 60)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",          # 覆盖已有输出
        "--clean",              # 清理 PyInstaller 缓存
        "--onefile",            # 单文件 exe
        "--windowed",           # 无控制台窗口（GUI 程序）
        "--name",
        "ProxyTool",            # 输出文件名
        f"--icon={ICON_ICO}",   # exe 图标
        f"--distpath={DIST_DIR}",   # 输出目录
        f"--workpath={WORK_DIR}",   # 工作目录
        f"--specpath={BUILD_DIR}",  # spec 文件目录
        # 将 icon.ico 打包进 exe，运行时通过 sys._MEIPASS 加载窗口图标
        f"--add-data={ICON_ICO};.",
        # 程序入口
        ENTRY_SCRIPT,
    ]

    print("[命令]", " ".join(cmd))
    subprocess.check_call(cmd)
    print(f"[OK] 打包完成，输出目录：{DIST_DIR}")


def print_summary() -> None:
    """打印打包结果摘要。"""
    exe_path = os.path.join(DIST_DIR, "ProxyTool.exe")
    print("\n" + "=" * 60)
    print("打包结果摘要")
    print("=" * 60)
    print(f"  可执行文件 : {exe_path} ({'存在' if os.path.exists(exe_path) else '缺失'})")
    print(f"  ICO 文件   : {ICON_ICO} ({'存在' if os.path.exists(ICON_ICO) else '缺失'})")
    print(f"  JPG 源文件 : {ICON_JPG}")
    print()
    print("说明：")
    print("  - 配置文件未打包进 exe，首次运行时会在 exe 旁自动生成：")
    print("      config.json / invalid_proxies.txt")
    print("  - 运行图标已嵌入 exe，并在 build 目录保留 icon.ico。")
    print("=" * 60)


def main() -> int:
    print("=" * 60)
    print("一键打包脚本 - ipproxy")
    print("=" * 60)
    try:
        ensure_pip()
        ensure_runtime_dependencies()
        ensure_package("pyinstaller", "PyInstaller")
        ensure_package("pillow", "PIL")
        convert_icon()
        run_pyinstaller()
        print_summary()
    except subprocess.CalledProcessError as e:
        print(f"[错误] 命令执行失败：{e}")
        return e.returncode or 1
    except Exception as e:
        print(f"[错误] 打包失败：{e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
