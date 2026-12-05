"""课表聚合插件：智行实时 → 智行缓存 → 教务缓存的回退链与缓存读写。

缓存落在 ``ctx.storage_dir``（默认 App/Plugin/schedule/storage/，可重建）。
登录态与上游访问经由 ``ctx.data`` 门面；本插件不直接持有凭据路径。
"""
