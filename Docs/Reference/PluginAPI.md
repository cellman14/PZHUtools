# Plugin API 参考

本文是 PZHUtools 插件契约的精确说明。`App/Runtime/` 是公开稳定面；
`PLUGIN_API_VERSION` 之外的内部实现可随时调整。插件开发入门见
[`Docs/HowTo/编写与分享插件.md`](../HowTo/编写与分享插件.md)。

## 版本

```python
from Runtime import PLUGIN_API_VERSION  # 当前为 1
```

- 插件清单的 `api_version` 必须等于当前程序的 `PLUGIN_API_VERSION`。
- 不兼容改动会递增该常量；加载器会拒绝旧插件并标记 `failed`，错误文本
  包含双方版本号。
- 兼容性承诺只覆盖 `App/Runtime/__init__.py` 的 `__all__` 导出：

  | 名称 | 说明 |
  |---|---|
  | `PLUGIN_API_VERSION` | 契约版本 |
  | `PluginManifest` | 插件清单类型 |
  | `PluginContext` | 插件上下文 |
  | `Plugin` | 插件基类 |
  | `PluginManager` / `LoadedPlugin` | 加载器（framework 使用） |
  | `create_app` / `get_manager` / `stop_plugins` | Flask 工厂（framework 使用） |
  | `json_response` / `error_response` | JSON 响应辅助 |
  | `MANAGER_KEY` / `LOADED_PLUGIN_STATES` / `plugin_module_name` | framework 辅助 |

## 目录结构

```text
App/Plugin/<key>/
├── __init__.py        # 必需（可为空）
├── manifest.py        # 必需，导出 MANIFEST: PluginManifest
├── plugin.py          # 必需，导出 create_plugin(ctx) -> Plugin
├── routes.py 等       # 可选，插件内部模块（相对导入）
├── static/            # 可选，自动挂载静态目录
└── storage/           # 可选，运行数据（gitignored）
```

- 扫描根：`Paths.plugin_root()`，开发时为 `App/Plugin/`。
- 跳过目录：`base`、`__pycache__`、以 `.` 开头的目录。
- 发现顺序：按目录名排序。
- 目录名必须等于 `MANIFEST.key`，否则拒绝加载。
- 插件模块以 `pzhutools_plugin_<key>` 为唯一包名加载；插件内部必须使用
  相对导入（`from .x import y`），避免不同作者的包名冲突。
- 失败时该插件已加载的模块会从 `sys.modules` 清除。

## 清单（PluginManifest）

```python
from Runtime import PluginManifest

MANIFEST = PluginManifest(
    key="hello",
    name="Hello",
    version="1.0.0",
    api_version=PLUGIN_API_VERSION,  # 默认即当前版本
    author="",
    description="",
    requires=("pzhunews",),
    static_url_path=None,
)
```

| 字段 | 类型 | 默认 | 校验 |
|---|---|---|---|
| `key` | `str` | 必填 | `^[a-z][a-z0-9_]{0,39}$`；与目录名一致 |
| `name` | `str` | 必填 | 非空 |
| `version` | `str` | 必填 | 非空 |
| `api_version` | `int` | `PLUGIN_API_VERSION` | 必须等于当前版本 |
| `author` | `str` | `""` | — |
| `description` | `str` | `""` | — |
| `requires` | `tuple[str, ...]` | `()` | 每个元素非空字符串；传入 list 会自动转 tuple |
| `static_url_path` | `str \| None` | `None` | 以 `/` 开头；规范化去掉尾部 `/` |

`requires` 是 `Adapters` 包名（如 `chaoxing`、`jwci`、`zx`、`pzhunews`）。
加载时用 `importlib.util.find_spec(package)` 检查，缺失则该插件 `failed`。

清单是 `frozen dataclass`，字段不可在运行期修改。

## 插件基类

```python
class Plugin:
    def __init__(self, ctx: PluginContext): ...
    def blueprint(self) -> Blueprint: ...  # 必须实现
    def start(self) -> None: ...           # 默认空
    def stop(self) -> None: ...            # 默认空
```

- `create_plugin(ctx)` 必须返回 `Plugin` 实例，否则插件 `failed`。
- `blueprint()` 必须返回 Flask `Blueprint`，否则注册失败、插件 `failed`。
- Blueprint 名称全局唯一；建议用插件 key。静态蓝图名
  `plugin_<key>_static` 由框架保留。
- 不要在 `__init__` 里启动线程；`start()` 在全部插件注册完成后按 key 顺序
  调用，`stop()` 在退出时逆序调用。

## 上下文（PluginContext）

`frozen dataclass`，字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `manifest` | `PluginManifest` | 本插件清单 |
| `config` | `ModuleType` | `Kernel.config.ServerConfig` 只读常量 |
| `paths` | `PluginPaths` | 只读路径根：`app_root` / `project_root` / `library_root`；不含 vault 与插件 storage |
| `accounts` | `AccountManager` | 登录状态与动作；不暴露 vault 路径 |
| `data` | `DataSources` | 学习通/教务/智行只读门面 |
| `storage_dir` | `Path` | 插件独占可写目录，已创建 |
| `logger` | `logging.Logger` | 名称 `pzhutools.plugin.<key>` |

### accounts（只读接口摘要）

| 方法 | 说明 |
|---|---|
| `status()` / `source_status(source)` | 各源登录状态 |
| `credential_state(source, kind)` | 凭据是否存在、保存时间、方式 |
| `start(source, method, **params)` | 发起登录（扫码/账密） |
| `poll(source, token)` | 轮询扫码会话 |
| `logout(source)` | 清除登录态 |
| `delete_credential(source, kind)` | 删除指定凭据 |
| `add_login_listener(fn)` / `remove_login_listener(fn)` | 登录成功通知（替代跨插件依赖） |

### data（只读门面摘要）

| 门面 | 方法 |
|---|---|
| `ctx.data.xuexitong` | `check()`、`pending_works()`、`pending_exams()`、`messages()`、`course_links()` |
| `ctx.data.academic` | `fetch_schedule(semester)` |
| `ctx.data.wecom` | `verify_token()`、`term_overview()`、`current_semester()`、`teaching_weeks()`、`month_events()`、`clear_cache()` |
| `ctx.data.statuses()` | 三个源的状态行 |

门面不登录、不写凭据；失败抛 `Kernel.exceptions` 中的 `AuthRequired` /
`UpstreamError` / `ConfigError`。

## 生命周期

```text
发现目录（排序）
  → 读取清单（import __init__.py 与 manifest.py，校验 key/api_version）
  → 检查 requires
  → 创建 storage_dir
  → create_plugin(ctx) 实例化
  → 注册蓝图（先 static，再业务蓝图）
  → 全部注册完成后，按 key 顺序 start()
  → app.run(...)
  → 退出时逆序 stop()
```

- 加载与注册在 `create_app()` 内完成；`start_all()` 由入口在 `app.run` 前显式调用。
- `register` 只处理状态为 `loaded` 的插件；注册失败会标记 `failed` 并清空路由记录。
- `start()` 失败同样标记 `failed`，但已注册路由仍存在；响应中保留错误文本。
- `stop()` 异常只记录日志，不影响其它插件。

## 失败状态与隔离

`state` 取值：`loaded`、`failed`、`disabled`。

| 失败点 | 结果 |
|---|---|
| `__init__.py` 缺失 | `failed`，`error` 说明缺文件 |
| 包导入失败 | `failed`，`error` 含异常类型与消息 |
| `MANIFEST` 缺失或类型错误 | `failed` |
| `key` 与目录名不一致 | `failed` |
| `api_version` 不匹配 | `failed` |
| `requires` 中的包不可导入 | `failed` |
| `create_plugin` 缺失或返回类型错误 | `failed` |
| `blueprint()` 返回非 Blueprint / 名称冲突 | `failed` |
| `start()` 抛异常 | `failed`（`error` 前缀 `start 失败`） |

单个插件失败不会阻止应用启动，也不影响其它插件。`disabled` 表示 key 在
`Kernel/config/Plugins.py` 的 `DISABLED_PLUGINS` 中，加载器直接跳过。

`LoadedPlugin` 记录：`key`、`directory`、`state`、`manifest`、`instance`、
`blueprint_names`、`routes`、`error`、`started`。

## 路由与静态

- 业务路由由插件 `blueprint()` 自行定义，路径不做任何改写。
- `/api/*` 统一有本机 Origin 校验（跨站请求返回 403 JSON），插件无需重复实现。
- `/api/*` 的 404/405/500 统一返回 JSON；非 `/api/` 路径保持 Flask 默认。
- 插件存在 `static/` 目录时，框架自动注册静态蓝图：
  - 蓝图名：`plugin_<key>_static`
  - URL 前缀：`manifest.static_url_path`，默认 `/plugin/<key>/static`
  - dashboard 插件使用 `/static`，保持前端 URL 不变。
- 框架保留 `GET /api/plugins`，插件不得注册同名路由。

## `GET /api/plugins`

响应：

```json
{
  "ok": true,
  "items": [
    {
      "key": "news",
      "name": "校园公告",
      "version": "1.0.0",
      "author": "PZHUtools",
      "description": "……",
      "state": "loaded",
      "error": "",
      "routes": [
        {"rule": "/api/news", "methods": ["GET"]},
        {"rule": "/api/news/refresh", "methods": ["POST"]}
      ]
    }
  ]
}
```

`routes` 只统计该插件 Blueprint（含静态蓝图）注册的规则，方法已去掉
`HEAD`/`OPTIONS`，按路径与方法排序。该接口只报告元数据与状态，**不是**
安全认证。

## 导入规则与信任边界

允许：

- `Runtime` 的公开导出
- `Kernel`、`Capabilities.Accounts`、`Capabilities.Data`
- `requires` 声明过的 `Adapters` 包，且只经其 `Src/Boot/*Boot` 入站面

禁止：

- import 其它 `Plugin.<key>`（共享逻辑放 `Kernel`）
- import `App.Main`
- 使用未声明的 `Adapters` 包
- 读写 vault 或其它插件目录

插件与主程序在**同一进程**内运行，拥有同等的 Python 权限，没有沙箱。
安装第三方插件等于信任其源码。分享文档必须要求使用者先阅读源码。

## 运行数据

- `ctx.storage_dir` 默认 `App/Plugin/<key>/storage/`。
- 设置 `PZHUTOOLS_DATA_DIR` 后为 `$DIR/plugins/<key>/`；vault 同时变为
  `$DIR/vault/`。
- 该目录已 gitignore；插件只能在这里写运行数据。数据应视为可重建缓存。

## 版本兼容策略

1. 只做新增（新字段带默认值、新导出名）→ 不递增 `PLUGIN_API_VERSION`。
2. 删除/重命名导出、改变参数或返回语义、改变加载规则 → 递增版本。
3. 加载器永远拒绝 `api_version` 不匹配的插件，不做静默降级。
4. 插件作者应在 `requires` 中只声明实际使用的库，并在版本升级后重新验证。
