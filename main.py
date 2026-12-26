"""Start the app. Run: python main.py "Sony earbuds under 10,000 yen" """

import sys
from pathlib import Path

# Lets the app run straight from the source folder, without installing it.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from mercari_shopper.cli import main

if __name__ == "__main__":
    sys.exit(main())
