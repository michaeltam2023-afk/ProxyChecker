# ProxyChecker

一个面向 HTTP 代理池的桌面检测工具。它帮助使用者从 API 或本地文件导入 `ip:port` 代理，以异步并发方式验证代理是否能访问指定目标；失效代理会自动从待检池移出，并保留可追溯的本地记录。

> 本项目用于对你拥有访问和使用授权的代理资源进行连通性检测。请遵守代理服务商、目标站点及所在地的法律法规与服务条款。

## 目录

- [功能特性](#功能特性)
- [架构](#架构)
- [快速开始](#快速开始)
- [配置](#配置)
- [使用说明](#使用说明)
- [支持的数据格式](#支持的数据格式)
- [项目结构](#项目结构)
- [测试与构建](#测试与构建)
- [贡献与许可证](#贡献与许可证)

## 功能特性

- API 拉取或本地文件导入代理，导入时跨有效池和失效池去重。
- 基于 `asyncio` 与 `aiohttp` 的并发 HTTP 代理检测；HTTP 状态码为 `200` 时判定为有效。
- 支持单代理检测、手动全量检测和可配置周期的自动检测。
- 可自定义检测目标 URL、检测周期（5–3600 秒），并在修改后持久化。
- 失效代理自动迁移到失效列表，记录获取时间、服务端过期时间、实际失效时间与有效时长。
- 无效代理以 JSON Lines 增量写入，重启后自动恢复；可在界面中导出或清理。
- Qt 图形界面保持与业务逻辑解耦，核心服务可独立测试。

## 架构

```text
PySide6 Views
     │ Qt signals / slots
     ▼
ProxyController
 ├── ProxyModel                 # 有效池 / 失效池的展示模型
 ├── ProxyImporter              # API 与文件导入
 ├── ProxyCheckerEngine         # aiohttp 并发检测
 ├── ProxyScheduler             # asyncio 定时调度
 ├── ConfigStorage              # config.json
 └── InvalidStorage             # invalid_proxies.txt（JSON Lines）
```

界面层仅负责交互和展示；`controllers` 编排流程；`services` 承载检测、导入和调度逻辑；`storage` 管理本地持久化。这种分层使检测引擎和调度器可在不启动 GUI 的情况下进行单元测试。

## 快速开始

### 环境要求

- Windows、macOS 或 Linux
- Python 3.10 或更高版本（GitHub Actions 使用 Python 3.12 构建 Windows 发布包）

### 安装并启动

```bash
git clone <your-repository-url>
cd ProxyChecker
python -m venv .venv
```

激活虚拟环境后安装依赖并运行：

```bash
# Windows PowerShell
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python main.py
```

如果 PowerShell 限制激活脚本，也可以直接使用虚拟环境解释器：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

首次运行会在程序目录生成 `config.json`；无效代理会保存到 `invalid_proxies.txt`。

## 配置

`config.json` 保存界面配置，格式如下：

```json
{
  "test_url": "http://httpbin.org/get",
  "check_interval": 30,
  "auto_check": false,
  "api_fetch_url": ""
}
```

| 字段 | 说明 | 默认值 |
| --- | --- | --- |
| `test_url` | 通过代理访问的 HTTP/HTTPS 测试地址 | `http://httpbin.org/get` |
| `check_interval` | 自动检测间隔，范围 5–3600 秒 | `30` |
| `auto_check` | 是否在下次启动时恢复自动检测状态 | `false` |
| `api_fetch_url` | 代理供应商 API 地址 | 空字符串 |

不要提交包含令牌、订单号或其他凭据的 `config.json`。建议将其保留为本地配置，并在提交前检查是否泄露敏感参数。

## 使用说明

1. 在“代理提取地址”中填写供应商 API，点击“提取代理”；或点击“导入文件”选择本地文件。
2. 设置一个允许使用代理访问的“检测目标 URL”，并按需设定检测周期。
3. 自动检测关闭时，可输入单个 `ip:port` 进行检测，或点击“立即检测全部”执行一轮全量检测。
4. 勾选“自动检测”后，程序会按设置的周期检测有效池。检测失败的条目将迁移到失效池并写入本地文件；自动模式下手动检测按钮会禁用，以避免并发操作冲突。
5. 在失效代理列表中可删除、导出选中项，或选择是否同步清空磁盘记录。

### 检测判定

每个代理以 `http://<ip>:<port>` 形式发送 GET 请求到 `test_url`。请求超时、连接异常或响应码非 `200` 均视为失效。默认单代理超时为 8 秒，并发数为 20；这两个值目前定义在 [`config.py`](config.py) 中。

## 支持的数据格式

### 纯文本

每行一个代理地址：

```text
1.2.3.4:8080
5.6.7.8:3128
```

### JSON Lines

常用于导入/恢复无效代理记录：

```json
{"ip":"1.2.3.4","port":8080,"obtained_at":"2026-01-01T12:00:00","expire_time":null,"invalidated_at":null}
```

### JSON API 响应

支持直接返回数组，或包含 `data` 数组的对象。每个记录至少应包含 `ip` 和 `port`；`province`、`city`、`isp`、`expire_time` 为可选字段：

```json
{
  "status": "success",
  "data": [
    {
      "ip": "1.2.3.4",
      "port": 8080,
      "province": "广东",
      "city": "深圳",
      "isp": "移动",
      "expire_time": "2026-12-31 23:59:59"
    }
  ]
}
```

## 项目结构

```text
.
├── main.py                 # 应用入口，整合 Qt 与 asyncio 事件循环
├── config.py               # 默认配置、路径和运行参数
├── controllers/            # UI 与业务服务的协调层
├── models/                 # ProxyItem 数据结构与 Qt 表格模型
├── services/               # 检测引擎、导入器、定时调度器
├── storage/                # 配置与失效代理持久化
├── utils/                  # 协程调度、时间格式化等工具
├── views/                  # PySide6 主窗口、列表和日志组件
├── tests/                  # 检测、调度、导入格式测试
├── build/                  # Windows 打包脚本与图标资源
└── .github/workflows/      # Windows Release 构建工作流
```

## 测试与构建

### 运行测试

```bash
python -m pytest
```

测试使用 mock 模拟网络请求，不需要真实代理或外部网络。

### 构建 Windows 单文件程序

```bash
python build/build.py
```

脚本会按需安装 `PyInstaller` 与 `Pillow`，生成图标并将单文件程序输出到 `build/dist/ProxyTool.exe`。也可运行 `build/一键打包.bat`。

推送以 `v` 开头的 Git tag 时，仓库内的 GitHub Actions 会构建 Windows 包、生成 SHA-256 校验文件并创建或更新对应 Release。

## 贡献与许可证

欢迎提交 Issue 和 Pull Request。提交前请运行测试，并保持业务逻辑与界面层的边界清晰。

当前仓库尚未声明许可证；在复用、分发或接受外部贡献前，建议维护者补充明确的开源许可证（例如 MIT 或 Apache-2.0）。
