"""Compatibility entrypoint: implementation in gestine.release_process. Do not remove."""
import sys
from gestine import release_process as _impl

sys.modules[__name__] = _impl
