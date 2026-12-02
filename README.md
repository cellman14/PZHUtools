# PZHUtools（攀大工具箱）

面向攀枝花学院的本地校园工具箱，V1 提供三类功能：

- **学习通待办与消息**：扫码/账密登录后聚合作业与考试倒计时、收件箱消息，统一进入 Feed 数据层。
- **课表聚合**：智行校园实时课表优先，教务系统（理论 + 实验）缓存回退，按周/按日展示。
- **校园公告与要闻**：抓取 `board.pzhu.cn` 公告栏与 `www.pzhu.cn` 攀大要闻 / 通知公告，本地归档、定时刷新。

## 快速开始

```bash
cd App/pzhutools
pip install -r requirements.txt
python Main.py
```

浏览器打开 `http://127.0.0.1:8768`，在「连接管理」页完成学习通扫码、教务登录与智行 token 获取。

## 安全边界

- 服务只监听 `127.0.0.1`，V1 不含账号体系；部署到公网前必须补充认证与访问控制。
- 登录态与凭据（`chaoxing_cookies.json`、`jwci_cookies.json`、`jwci_credentials.bin`、`zx_token.json` 等）只保存在本机 `Data/` 下，已由 `.gitignore` 排除，不入库、不外传。

## 目录

- `App/pzhutools/`：应用主模块（Flask 看板、Feed 数据层、前端）。
- `Library/chaoxing/`、`Library/jwci/`、`Library/pzhunews/`：学习通、教务、校园公告库。
- `Docs/`：使用教程（Tutorial）、操作步骤（HowTo）、事实参考（Reference）与取舍说明（Explanation）。
  维护入口：`Docs/Reference/CurrentStatus.md`（架构/接口/测试）与 `Docs/Reference/SystemRequirements.md`（需求积累）。

## 许可

MIT，见 `LICENSE`。
