"""Pytest configuration.

Ensures the project root is on sys.path so tests can `import app.*`
when pytest is run from the repository root.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
