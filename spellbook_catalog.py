"""Compatibility entrypoint: implementation in gestine.spellbook_catalog. Do not remove."""
import sys
from gestine import spellbook_catalog as _impl

if __name__ == "__main__":
    _impl.main()
else:
    sys.modules[__name__] = _impl
