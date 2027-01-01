"""Legacy import/entrypoint; use gestione.android_release."""
import sys
from gestione import android_release as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
