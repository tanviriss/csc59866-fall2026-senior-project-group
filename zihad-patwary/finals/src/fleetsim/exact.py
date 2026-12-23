"""Part 6, exact reference. Section 2 defines two reference values.

scoring reference:     nearest rank, position ceil(q * N) counting from 1
bound check reference: the ddsketch package's rank, q * (N - 1) counting from 0

Fractions avoid floating point surprises such as 0.99 * 1,001,000 landing a
hair below 990,990.
"""

import math
from fractions import Fraction


def _frac(q):
    return Fraction(repr(float(q)))


def nearest_rank(sorted_values, q):
    n = len(sorted_values)
    pos = math.ceil(_frac(q) * n)
    return float(sorted_values[max(pos, 1) - 1])


def package_rank(sorted_values, q):
    n = len(sorted_values)
    idx = math.floor(_frac(q) * (n - 1))
    return float(sorted_values[idx])
