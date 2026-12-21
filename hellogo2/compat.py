"""在 CPython 3.8 上加载 MediaPipe 0.10.32 的通用 Python 3 包。"""

import __future__
import sys
from importlib.machinery import PathFinder, SourceFileLoader


class _DelayedAnnotations(SourceFileLoader):
    def get_code(self, fullname):
        # 3.8 不能直接求值 list[T]。仅在导入 MediaPipe 时延迟类型注解。
        return compile(self.get_source(fullname), self.path, "exec",
                       flags=__future__.annotations.compiler_flag)


class _MediaPipeFinder:
    @staticmethod
    def find_spec(fullname, path, target=None):
        if fullname.startswith("mediapipe.tasks."):
            spec = PathFinder.find_spec(fullname, path)
            if spec and isinstance(spec.loader, SourceFileLoader):
                spec.loader = _DelayedAnnotations(fullname, spec.origin)
                return spec


def load_mediapipe():
    if sys.version_info >= (3, 9):
        import mediapipe
        return mediapipe

    sys.meta_path.insert(0, _MediaPipeFinder)
    try:
        import mediapipe
    finally:
        sys.meta_path.remove(_MediaPipeFinder)
    if mediapipe.__version__ == "0.10.32":
        import importlib_resources
        from mediapipe.tasks.python.core import mediapipe_c_bindings

        mediapipe_c_bindings.resources = importlib_resources
    return mediapipe
