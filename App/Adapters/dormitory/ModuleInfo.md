# ModuleInfo — dormitory

攀枝花学院学生社区（公寓外网，`172.31.129.65/PzhuXGNew/DormitoryWeb`）公开接口适配库：

- `specs`：站点地址、`APIFactory` 端点、六个栏目的 `NodeNum` 与频道 key；
  `detail_url` 把 `PNodeNum`/`Id` 做 Base64 生成可读详情页地址
- `client`：一次 POST 批量查询的 `DormitoryClient`；校验 `errorCode == 1`
  与 `items.<ReqName>`，失败分 `DormitoryFetchError` / `DormitoryParseError`
- `parse`：列表项 → 公告行（标题、链接、发布日期、纯文本摘要）；只取列表
  字段，不请求详情正文
- `Src/Boot/DormitoryBoot.py`：唯一跨模块入站表面（BootFile），提供频道枚举
  与 `fetch_list_page`

频道：通知公告 `00980901`、新闻动态 `00980906`、社区安全通报 `00980903`、
社区文化 `00980902`、公示区 `00980904`、社区生活 `00980905`。

站点为公开只读数据（L0），无需登录；接口只在校园网/VPN 内可达，校外刷新
失败时由能力层保留上一份快照。本模块不运行、不落盘、不持有 Web 路由。

语言族：Python
