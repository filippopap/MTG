"""Compatibility entrypoint: implementation in gestione.release_process. Do not remove."""
import sys
from gestione import release_process as _impl

sys.modules[__name__] = _impl
