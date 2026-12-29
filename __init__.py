"""Hoshino 插件入口（壳）。

好友功能不依赖账号库之外的业务模块；账号解析、登录会话与好友协议都由
安装好的 ``pcr-account`` 提供。
"""

if __package__:
    from .service import sv
else:  # pytest / 脚本把仓库根当普通模块导入时
    sv = None

__all__ = ["sv"]
