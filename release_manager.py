"""Compatibility entrypoint: implementation in gestione.release_manager. Do not remove."""
import sys
from gestione import release_manager as _impl

sys.modules[__name__] = _impl
