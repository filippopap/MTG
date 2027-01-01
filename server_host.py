"""Compatibility entrypoint: implementation in gestine.server_host. Do not remove."""
import sys
from gestine import server_host as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
