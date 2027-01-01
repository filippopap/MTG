"""Compatibility entrypoint: implementation in gestine.auto_restart. Do not remove."""
import sys
from gestine import auto_restart as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
