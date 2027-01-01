"""Legacy import/entrypoint; use gestione.studio_launcher."""
import sys
from gestione import studio_launcher as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
