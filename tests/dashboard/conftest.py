import sys
from pathlib import Path

# Streamlit adds the folder of the app to the path. The tests do the same.
sys.path.insert(0, str(Path(__file__).parents[2] / "dashboard"))
