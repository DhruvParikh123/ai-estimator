import os
import sys

# Ensure engine directory is in sys.path so modules can import each other seamlessly
engine_dir = os.path.dirname(os.path.abspath(__file__))
if engine_dir not in sys.path:
    sys.path.insert(0, engine_dir)
