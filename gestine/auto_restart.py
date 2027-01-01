"""Legacy import/entrypoint; use gestione.auto_restart."""
import sys
from gestione import auto_restart as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
