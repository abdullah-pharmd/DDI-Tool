"""
Runtime safety checks must not be `assert` statements: `python -O` removes them.
Nothing under src/ or app.py may contain one.
"""
import ast
import glob
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FILES = sorted(glob.glob(os.path.join(ROOT, "src", "*.py"))) + [os.path.join(ROOT, "app.py")]


def test_no_assert_statements_in_runtime_code():
    offenders = []
    for path in FILES:
        tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
        offenders += [f"{os.path.relpath(path, ROOT)}:{n.lineno}" for n in ast.walk(tree)
                      if isinstance(n, ast.Assert)]
    assert offenders == []


def test_phenytoin_invariant_check_survives_python_O():
    # km = 1e-300 is positive (passes input validation) but km + css == css in
    # floating point, so the Michaelis-Menten dose equals Vmax exactly and the
    # saturation invariant is violated. A real check raises RuntimeError even
    # under `python -O`; a bare assert would be stripped and the call would return.
    code = (
        "import sys; sys.path.insert(0, 'src')\n"
        "import pk_engine as p\n"
        "try:\n"
        "    p.phenytoin_pk(70, 10.0, 175, 'male', km_mg_l=1e-300, formulation='free_acid')\n"
        "    print('returned')\n"
        "except RuntimeError as e:\n"
        "    print('raised', e)\n"
    )
    out = subprocess.run([sys.executable, "-O", "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.startswith("raised"), out.stdout
