import math
import shutil
import subprocess as sp
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path.cwd()


def check(program, data, expected, errors=0, cwd=root):
    p = sp.run([root / program], input=data, text=True, cwd=cwd,
               capture_output=True, timeout=5, check=True)
    values = [float(s) for s in p.stdout.splitlines()
              if s and s[0] in "-0123456789" and ":" not in s]
    assert len(values) == len(expected), p
    for actual, ref in zip(values, expected):
        assert abs(actual - ref) < 1e-6, (actual, ref)
    assert len(p.stderr.splitlines()) == errors, p.stderr


middle = math.sin(0.5)
trap = math.sin(1) / 2
check("runtime", Path("demo.txt").read_text(), [middle, 6, trap, 6, 2])
check("linked", "0\n1 0 1 1\n", [middle], 1)
for program, prefix in [("linked", ""), ("runtime", "0\n")]:
    check(program, prefix + "2 17 13\n2 12 12\n2 1 55\n2 36 12\n",
          [1, 12, 1, 12])
    check(program, prefix + "1 1 1 1\n1 3.14159265 0 0.001\n", [0, -2])
    check(program, prefix + "1 0 1 0\n1 0 1 -1\n1 nan 1 1\n2 1 0\n"
          "2 -1 4\n2 3 4 5\n2 2147483648 1\n1 0\n2 8 6", [2], 8)
    ref = (0.6 * math.sin(.3) + .4 * math.sin(.8) if not prefix else
           .3 * math.sin(.6) + .2 * (math.sin(.6) + math.sin(1)))
    check(program, prefix + "1 0 1 0.6\n", [ref])

with TemporaryDirectory() as tmp:
    shutil.copy("libfirst.so", tmp)
    check("runtime", "0\n1 0 1 1\n", [middle], 1, tmp)
    sp.run(["gcc", "-shared", "-fPIC", "-xc", "-", "-o", tmp + "/libsecond.so"],
           text=True, input="float sin_integral(float a,float b,float e){return 0;}",
           check=True)
    check("runtime", "0\n2 48 18\n", [6], 1, tmp)

for program in ["linked", "runtime"]:
    deps = sp.check_output(["readelf", "-d", program], text=True)
    assert ("libfirst.so" in deps) == (program == "linked")
    assert "libsecond.so" not in deps
print("PASS: numerical methods, gcd, input, switching, load failures, ELF dependencies")
