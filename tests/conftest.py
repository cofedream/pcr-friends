"""pytest 公共夹具：加载插件壳时注入最小的 hoshino / nonebot 桩。"""

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "pcr_friends_shell_under_test"


class FakeLogger:
    def __init__(self):
        self.errors = []
        self.warnings = []
        self.infos = []

    def error(self, message, *args, **kwargs):
        self.errors.append(str(message))

    def warning(self, message, *args, **kwargs):
        self.warnings.append(str(message))

    def info(self, message, *args, **kwargs):
        self.infos.append(str(message))


class FakeService:
    def __init__(self, name, help_="", visible=None, bundle=None,
                 enable_on_default=None, **kwargs):
        self.name = name
        self.help = help_
        self.help_ = help_
        self.visible = visible
        self.bundle = bundle
        self.enable_on_default = enable_on_default
        self.logger = FakeLogger()
        self.fullmatches = {}
        self.prefixes = {}

    def on_fullmatch(self, *words, only_to_me=False):
        if len(words) == 1 and not isinstance(words[0], str):
            words = words[0]

        def deco(func):
            for word in words:
                self.fullmatches[word] = func
            return func

        return deco

    def on_prefix(self, *words, only_to_me=False):
        if len(words) == 1 and not isinstance(words[0], str):
            words = words[0]

        def deco(func):
            for word in words:
                self.prefixes[word] = func
            return func

        return deco


def load_plugin():
    """把仓库根目录当插件包加载，返回注册到的 Service 与命令。"""
    services = []
    commands = []

    class Service(FakeService):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            services.append(self)

    def on_command(name, aliases=(), **kwargs):
        def deco(func):
            commands.append(
                SimpleNamespace(
                    name=name, aliases=tuple(aliases), func=func, kwargs=kwargs
                )
            )
            return func

        return deco

    logger = FakeLogger()
    nonebot = types.ModuleType("nonebot")
    nonebot.logger = logger
    nonebot.on_command = on_command

    hoshino = types.ModuleType("hoshino")
    hoshino.Service = Service
    typing_module = types.ModuleType("hoshino.typing")
    typing_module.CommandSession = type("CommandSession", (), {})
    typing_module.CQEvent = type("CQEvent", (), {})
    typing_module.HoshinoBot = type("HoshinoBot", (), {})
    hoshino.typing = typing_module

    names = ("hoshino", "hoshino.typing", "nonebot")
    saved = {name: sys.modules.get(name) for name in names}
    sys.modules["hoshino"] = hoshino
    sys.modules["hoshino.typing"] = typing_module
    sys.modules["nonebot"] = nonebot

    for name in list(sys.modules):
        if name == PACKAGE_NAME or name.startswith(PACKAGE_NAME + "."):
            del sys.modules[name]

    spec = importlib.util.spec_from_file_location(
        PACKAGE_NAME,
        ROOT / "__init__.py",
        submodule_search_locations=[str(ROOT)],
    )
    package = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE_NAME] = package
    spec.loader.exec_module(package)

    service_module = sys.modules[PACKAGE_NAME + ".service"]
    return SimpleNamespace(
        package=package,
        module=service_module,
        sv=service_module.sv,
        services=services,
        commands=commands,
        logger=logger,
        saved=saved,
    )


def unload_plugin(loaded):
    for name in list(sys.modules):
        if name == PACKAGE_NAME or name.startswith(PACKAGE_NAME + "."):
            del sys.modules[name]
    for name, value in loaded.saved.items():
        if value is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = value


@pytest.fixture
def plugin():
    loaded = load_plugin()
    try:
        yield loaded
    finally:
        unload_plugin(loaded)
