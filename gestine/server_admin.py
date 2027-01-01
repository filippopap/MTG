"""Legacy import/entrypoint; use gestione.server_admin."""
import sys
from gestione import server_admin as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
