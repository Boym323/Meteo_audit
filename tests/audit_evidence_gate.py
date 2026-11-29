"""Gate tests that validate local audit outputs excluded from public Git."""
from pathlib import Path
import sys
import unittest

def load_tests_with_local_evidence(module_name, tests, required_paths):
    module = sys.modules[module_name]
    root = Path(module.__file__).resolve().parents[1]
    missing = [item for item in required_paths if not (root / item).is_file()]
    if not missing:
        return tests
    @unittest.skip("requires local audit evidence excluded from the public repository")
    def evidence_bundle_required():
        pass
    return unittest.TestSuite([unittest.FunctionTestCase(evidence_bundle_required)])
