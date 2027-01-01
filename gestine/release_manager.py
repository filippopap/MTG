"""Legacy import/entrypoint; use gestione.release_manager."""
import sys
from gestione import release_manager as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
