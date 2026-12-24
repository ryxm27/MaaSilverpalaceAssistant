"""Development entry shim for MPE ProjectInterface.

ProjectInterface resolves ``agent.child_args`` relative to the directory
containing ``interface.json`` (``assets/`` in the source tree). The real
agent lives at the repository root's ``agent/`` directory and is copied to
``<install>/agent`` by ``tools/install.py`` for released packages. This shim
forwards the source-tree invocation to the real agent entry point.
"""

from __future__ import annotations

import sys
from pathlib import Path

_AGENT_DIR = Path(__file__).resolve().parents[2] / "agent"
if str(_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(_AGENT_DIR))

from main import main  # type: ignore[import-not-found]


if __name__ == "__main__":
    main()
