"""Legacy import/entrypoint; use gestione.verify_release."""
import sys
from gestione import verify_release as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
