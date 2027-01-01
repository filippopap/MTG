"""Compatibility entrypoint: implementation in gestine.verify_release. Do not remove."""
import sys
from gestine import verify_release as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
