"""Compatibility entrypoint: implementation in gestione.auto_restart. Do not remove."""
import sys
from gestione import auto_restart as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
