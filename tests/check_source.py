"""Parse Python sources without importing host or loading a model."""
import ast
from pathlib import Path
root=Path(__file__).resolve().parents[1]
files=sorted(root.rglob("*.py"))
for p in files:ast.parse(p.read_text(),filename=str(p.relative_to(root)))
print(f"Parsed {len(files)} Python source files.")
