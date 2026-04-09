"""LLM provider adapters (v1) registered as separate implementations."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.dirname(__file__))
if _SRC_DIR and _SRC_DIR not in sys.path:
    sys.path.append(_SRC_DIR)
