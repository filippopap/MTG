"""Compatibility entrypoint: implementation in gestine.studio_launcher. Do not remove."""
import sys
from gestine import studio_launcher as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
