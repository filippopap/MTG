"""Legacy import/entrypoint; use gestione.spellbook_catalog."""
import sys
from gestione import spellbook_catalog as _impl
if __name__ == "__main__":
    raise SystemExit(_impl.main())
else:
    sys.modules[__name__] = _impl
