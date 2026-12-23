"""Run or resume a grid: python3 run_grid.py config/ordinary_example.json

The same command resumes an interrupted grid. See README.md and DESIGN.md Section 11.
"""

import sys

from fleetsim.runner import main

if __name__ == "__main__":
    sys.exit(main())
