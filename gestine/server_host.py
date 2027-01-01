"""Legacy import/entrypoint; use gestione.server_host."""
import sys
from gestione import server_host as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
