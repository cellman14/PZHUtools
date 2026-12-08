"""格式转换工具：页面完全由 ``static/`` 下的前端承载，Python 侧没有业务逻辑。

清单声明 ``ui = ["iframe"]``，宿主把 ``static/`` 挂到
``/tools/pzhutools/toolbox/``，入口是 ``static/index.html``。转换全部在浏览器
里完成，文件不出本机，所以这里既不需要 ``data`` 也不需要 ``http``。
"""


def setup(ctx):
    """iframe 工具不注册 Schema 页面与动作；保留空实现满足运行时约定。"""
