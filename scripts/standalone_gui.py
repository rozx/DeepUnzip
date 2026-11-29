#!/usr/bin/env python3
"""
Standalone entry point of the graphical program (`deepunzip-gui`).
This script is the one PyInstaller packages for `poetry run build --gui`.
"""

import sys

from deepunzip.gui.app import main

if __name__ == "__main__":
    sys.exit(main())
