"""Legacy import/entrypoint; use gestione.release_process."""
import sys
from gestione import release_process as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
