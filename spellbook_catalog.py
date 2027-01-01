"""Compatibility entrypoint: implementation in gestione.spellbook_catalog. Do not remove."""
import sys
from gestione import spellbook_catalog as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
