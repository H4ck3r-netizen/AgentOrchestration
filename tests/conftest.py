# conftest.py - ensure src is on path for all tests
import sys
import os

# Add the project root to sys.path so 'src' package is importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
