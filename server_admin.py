"""Compatibility entrypoint: implementation in gestione.server_admin. Do not remove."""
import sys
from gestione import server_admin as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
