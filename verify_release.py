"""Compatibility entrypoint: implementation in gestione.verify_release. Do not remove."""
import sys
from gestione import verify_release as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
