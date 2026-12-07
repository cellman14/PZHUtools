"""攀枝花学院公开站点抓取库：公告栏（board.pzhu.cn）与官网要闻/公告（www.pzhu.cn）。

内部模块：http_client（限速 HTTP）、html_content（正文/附件抽取）、
board、news（两站列表与详情解析）、pzhu_time（日期与时间戳）、pzhu_item（条目值对象）。
跨模块只经 Src/Boot/PzhuNewsBoot 导入。
"""
