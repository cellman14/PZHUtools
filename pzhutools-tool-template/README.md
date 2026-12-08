# pzhutools-tool-template

PZHUtools 工具模板：一个 `tool.toml` 加一个 `main.py`，只依赖标准库。

## 三步跑起来

1. **重命名目录**为你的工具名（例如 `my-tool`）。目录名必须等于 `tool.toml`
   里 `id` 的后半段，否则宿主拒绝加载。
2. **修改 `tool.toml`**：`id = "yourname/my-tool"`，补上 `name`、`summary`、`author`。
3. **启动开发模式**（在 PZHUtools 仓库根目录执行）：

   ```
   pzhutools dev <本目录路径>
   ```

   浏览器打开终端打印的地址即可看到页面；改 `main.py` 后宿主自动重载。
   开发模式使用独立的临时数据库，不会动正式数据。

没有 PZHUtools 仓库时也可以先跑模板自带的 smoke test：

```
python -m unittest discover -s tests -v
```

## 目录结构

```
tool.toml           清单：id、版本、api=1、[requires] 能力声明
main.py             入口：setup(ctx) 注册页面与动作
tests/test_smoke.py 冒烟测试（含 FakeContext，不依赖宿主）
.github/workflows/ci.yml
```

## 你能用的东西

`ctx` 上只有 `tool.toml` 的 `[requires]` 里声明过的能力；没声明就访问会抛
`CapabilityNotDeclared`。

| 能力 | 声明写法 | 用途 |
| --- | --- | --- |
| accounts | 无需声明 | 登录状态（隐式提供，只读） |
| data | `data = ["todo"]` | 待办、消息、课表、公告（只读） |
| http | `http = ["example.com"]` | 白名单域名内的 GET/POST |
| storage | `storage = ["kv"]` | 本工具独占的键值与文件存储 |
| jobs | `jobs = true` | 定时任务（daily/every/cron） |
| notify | `notify = true` | 通知（每小时限 10 条） |
| ui | `ui = ["page"]` | 页面与动作 |

## 规则

- 只用标准库；不要 `import requests`，不要直接开 socket，联网一律走 `ctx.http`。
- 不读数据库、不写宿主目录；需要持久化用 `ctx.storage`。
- 页面渲染函数与动作回调抛异常只会让本次请求失败，不会拖垮宿主。
- `api = 1` 是当前唯一支持的工具 API 版本。

完整指南见 PZHUtools 仓库 `Docs/Guides/编写工具.md` 与 `Docs/Guides/发布工具.md`。
