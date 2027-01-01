"""Legacy import/entrypoint; use gestione.check_sources."""
import sys
from gestione import check_sources as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
