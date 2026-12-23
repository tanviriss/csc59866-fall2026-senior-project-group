"""Side check for the Section 11.5 change: does a KLL sketch repeat from run to run?

Builds a KLL sketch (Apache DataSketches, k = 200) from the values 0 to 99,999 in
order and prints its p99 and a hash of its serialized bytes. Run it twice, in two
separate processes. The simulator's C5 and F4 rules need identical bytes.

Run:  python3 experiments/kll_repeatability.py   (needs: pip install datasketches)
"""

import hashlib
import platform
from importlib.metadata import version

import datasketches

s = datasketches.kll_doubles_sketch(200)
for i in range(100_000):
    s.update(float(i))
b = s.serialize()
print(f"datasketches {version('datasketches')} "
      f"python {platform.python_version()}: p99 {s.get_quantile(0.99)}, "
      f"{len(b)} bytes, sha256 {hashlib.sha256(b).hexdigest()[:12]}")
