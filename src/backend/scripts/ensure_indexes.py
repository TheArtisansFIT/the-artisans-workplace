"""One-time database collection and index setup.

Run manually or as a release step when schemas change -- never on app boot:

    python -m backend.scripts.ensure_indexes

Equivalent to:

    flask init-db
"""
import sys
from pathlib import Path

# Allow running from any working directory: src/backend/scripts -> src
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from database.initialize import init_database

if __name__ == "__main__":
    init_database()
