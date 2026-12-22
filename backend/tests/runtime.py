import atexit
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

# 按创建的逆序关闭客户端和 SQLite 连接，再清理各自的目录。
resources = ExitStack()
atexit.register(resources.close)


def temporary_root() -> Path:
    parent = Path(__file__).parent / ".runtime"
    parent.mkdir(exist_ok=True)
    return Path(resources.enter_context(TemporaryDirectory(dir=parent)))
