"""Compatibility entrypoint: implementation in gestione.studio_launcher. Do not remove."""
import sys
from gestione import studio_launcher as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
