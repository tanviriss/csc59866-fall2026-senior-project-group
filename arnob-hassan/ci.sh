#!/bin/sh
set -eu
python -m py_compile pipeline.py
python pipeline.py test
