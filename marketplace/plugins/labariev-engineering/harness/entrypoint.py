"""Load sibling modules with isolated Python startup."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from server import main

main()
