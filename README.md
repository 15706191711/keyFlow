# KeyFlow（键流）v1.0

面向 Windows 的按键宏：**录制 → 保存为 JSON → 全局热键触发 → 回放（含宏级循环与紧急停止）**。

设计说明见 `docs/说明.md`。

## 环境

- Windows 10/11
- Python 3.9+（建议 3.10+）

## 安装

在项目根目录执行：

```bash
python -m pip install -r requirements.txt
```

依赖：`PySide6`（界面）、`keyboard`（全局按键监听与模拟）、`qtawesome`（Material 风格按钮图标）。

若 `pip` 报代理错误（例如 `ProxyError: Cannot connect to proxy`），常见原因是：

- 环境变量里残留了无效代理；或
- 用户级 `pip.ini` 里写了空的 `proxy =`（会让部分 pip 版本行为异常）。

处理方式：

1. 在项目根目录执行（会临时清空代理变量）：`powershell -ExecutionPolicy Bypass -File scripts\install_deps.ps1`
2. 或手动检查并清空：`HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY` 等环境变量后，再执行 `python -m pip install -r requirements.txt`。

## 运行

```bash
python main.py
```

- 数据目录默认：`项目根/data/`（含 `settings.json` 与宏库目录）。
- 可在程序「设置」页修改 **JSON 宏库存储路径**。
- 示例宏：`data/macros/` 下已带一个 `批量处理标签（示例）` 文件，启动后可在列表中看到。

## 数据格式

宏为单个 JSON 文件，字段见 `keyflow/models.py` 中 `Macro.to_dict()`。可导入/导出与他人共享。

## 权限说明

`keyboard` 在 Windows 上通常需要**以管理员身份运行**或允许低层钩子，才能稳定捕获全局热键；若热键无响应，请尝试管理员启动终端后再运行 `python main.py`。
