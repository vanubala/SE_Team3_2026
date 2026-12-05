"""The registration and assignment services only use app/domain, never SQLAlchemy."""
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).parents[2]


def test_services_load_without_sqlalchemy():
    code = (
        "import sys, app.services.registration_service, app.services.assignment_service; "
        "sys.exit(any(name.split('.')[0] == 'sqlalchemy' for name in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", code], cwd=BACKEND).returncode == 0
