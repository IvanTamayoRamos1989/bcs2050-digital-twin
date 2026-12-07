import sys
from pathlib import Path

LAPAZ = Path(__file__).resolve().parents[1] / "backend" / "pipeline" / "lapaz"
sys.path.insert(0, str(LAPAZ))
sys.path.insert(0, str(LAPAZ / "planeacion"))
