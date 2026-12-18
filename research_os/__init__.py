"""Import namespace for the hyphenated Research OS source directory."""
from pathlib import Path

__path__ = [str(Path(__file__).resolve().parent.parent / "research-os")]
