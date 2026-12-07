"""Run every rubric test in one go (Member 3).

    python tests/run_all.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ok = True
for name in ("test_core.py", "test_protocols.py", "test_features.py"):
    print(f"=== {name} ===")
    ok &= subprocess.call([sys.executable, os.path.join(HERE, name)], cwd=HERE) == 0
print("ALL PASSED" if ok else "SOME TESTS FAILED")
sys.exit(0 if ok else 1)
