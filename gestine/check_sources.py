"""Source-only Python suite. Asset-dependent checks run in the full isolated release gate."""
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSET_TESTS = {
    "test_editor_features.EditorFeatures.test_cuts_and_health",
    "test_editor_features.EditorFeatures.test_loopback_health_proof",
    "test_editor_features.EditorFeatures.test_private_health_and_public_readonly",
    "test_supervised_start.SupervisedStartTests.test_real_worker_health_using_venv",
    "test_web_server.WebTests.test_static_and_security_headers",
}

def flatten(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flatten(test)
        else:
            yield test

def source_tests():
    all_tests = list(flatten(unittest.defaultTestLoader.discover(str(ROOT / "tests"))))
    excluded = {test.id() for test in all_tests if test.id() in ASSET_TESTS}
    if excluded != ASSET_TESTS:
        raise RuntimeError(f"Unknown asset-dependent tests: {ASSET_TESTS - excluded}")
    print("Deferred to isolated release gate:", ", ".join(sorted(excluded)), flush=True)
    suite = unittest.TestSuite(test for test in all_tests if test.id() not in excluded)
    return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1

def main():
    with tempfile.TemporaryDirectory(prefix="mtg-source-tests-") as data:
        os.environ["MTG_DATA_DIR"] = data
        for key in ("MTG_WEB_DIST", "MTG_WATCH_PARENT", "MTG_ALLOWED_HOSTS",
                    "MTG_AUTO_BRACKET", "MTG_HEALTH_TOKEN"):
            os.environ.pop(key, None)
        return source_tests()


if __name__ == "__main__":
    raise SystemExit(main())
