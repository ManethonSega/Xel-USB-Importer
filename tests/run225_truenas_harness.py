"""Controlled loader for pristine TrueNAS 22.12 source; never application runtime."""
from contextlib import asynccontextmanager
import importlib.util
from pathlib import Path
import sys
import types


ROOT = Path(__file__).resolve().parents[1]
PRISTINE = ROOT / "third_party" / "truenas-scale-22.12" / "pristine"


def _decorator(*args, **kwargs):
    def apply(value):
        return value
    return apply


class Service:
    def __init__(self, middleware=None):
        self.middleware = middleware
        self.logger = types.SimpleNamespace(info=lambda *args, **kwargs: None)


class CallError(Exception):
    pass


class JobProgressBuffer:
    def __init__(self, job):
        self.job = job

    def set_progress(self, percent, **kwargs):
        self.job.set_progress(percent, **kwargs)

    def flush(self):
        pass


@asynccontextmanager
async def asyncnullcontext():
    yield


class _Timeout:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


def install_stubs():
    modules = {
        "async_timeout": types.ModuleType("async_timeout"),
        "psutil": types.ModuleType("psutil"),
        "middlewared": types.ModuleType("middlewared"),
        "middlewared.job": types.ModuleType("middlewared.job"),
        "middlewared.schema": types.ModuleType("middlewared.schema"),
        "middlewared.service": types.ModuleType("middlewared.service"),
        "middlewared.utils": types.ModuleType("middlewared.utils"),
        "middlewared.utils.contextlib": types.ModuleType("middlewared.utils.contextlib"),
    }
    modules["async_timeout"].timeout = lambda seconds: _Timeout()
    modules["psutil"].disk_partitions = lambda: []
    modules["middlewared.job"].JobProgressBuffer = JobProgressBuffer
    for name in ("Dict", "List", "Str"):
        setattr(modules["middlewared.schema"], name, lambda *args, **kwargs: None)
    for name in ("accepts", "returns"):
        setattr(modules["middlewared.schema"], name, _decorator)
    modules["middlewared.service"].accepts = _decorator
    modules["middlewared.service"].returns = _decorator
    modules["middlewared.service"].job = _decorator
    modules["middlewared.service"].private = _decorator
    modules["middlewared.service"].Service = Service
    modules["middlewared.service"].CallError = CallError
    async def unavailable(*args, **kwargs):
        raise AssertionError("Harness must replace the upstream process function")
    modules["middlewared.utils"].Popen = unavailable
    modules["middlewared.utils"].run = unavailable
    modules["middlewared.utils.contextlib"].asyncnullcontext = asyncnullcontext
    sys.modules.update(modules)


def load(name):
    if name not in ("import_disk", "import_disk_linux"):
        raise ValueError("Unknown pristine module")
    install_stubs()
    module_name = "xel_run225_pristine_" + name
    spec = importlib.util.spec_from_file_location(module_name, PRISTINE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module