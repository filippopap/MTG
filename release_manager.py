"""Compatibility entrypoint: implementation in gestine.release_manager. Do not remove."""
import sys
from gestine import release_manager as _impl

sys.modules[__name__] = _impl
