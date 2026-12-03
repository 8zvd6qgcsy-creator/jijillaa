# Changelog

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [Unreleased]

### 新增

- **GitHub Actions CI**：新增 `.github/workflows/ci.yml`，在 Push / PR 时自动在 Python 3.11–3.12 上执行 `py_compile` 语法检查与全量 `unittest` 测试（与定时监控工作流分离）。
- **项目配置**：新增 `.gitignore`（忽略 `__pycache__/`、`*.pyc`、`.env`、`.DS_Store`）。

### 修复

- **延迟加载配置与安全校验**：将环境变量读取从模块导入期移至 `load_config()`，去除首尾空白并校验非空，支持无环境变量导入与单元测试。
- **非 JSON 错误响应与空数据防护**：`get_balance()` 安全解析 JSON（遇到 502 HTML 等非 JSON 错误页不再抛出 `JSONDecodeError`），并兼容 `balance_infos` 为 `None` 或空列表的情况。
- **失败退出码**：当余额查询或 Bark 推送失败时，在发送 `⚠️ 查询失败` 告警后返回非零退出码 `1`，使 GitHub Actions 正确标红失败任务（同时捕获告警二次异常）。

### 优化

- **北京时间与多币种格式化**：新增纯函数 `format_notification()`，统一使用北京时间（`Asia/Shanghai` / UTC+8），按币种分组展示标题余额（避免 CNY 与 USD 直接相加）。
- **网络重试与连接复用**：新增 `create_session()`，复用 `requests.Session` 并对 `GET` 的 429/5xx 瞬时错误配置有限次退避重试。
- **依赖与 CI 验证**：新增 `requirements.txt`，并在 `.github/workflows/token-monitor.yml` 中增加 `unittest` 自动化测试步骤。

### 测试

- 在 `tests/test_bark_notifier.py` 新增 2 条测试（总计 9 条），覆盖空余额列表格式化及 `send_bark()` 响应状态返回（原 7 条覆盖配置校验、非 JSON 错误、空数据、多币种/北京时间格式化及成功/失败退出码路径）。

### 文档

- 更新 `README.md`：补充 CI 状态徽章、完整文件结构与本地 `unittest` 测试命令。
