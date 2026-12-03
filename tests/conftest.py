import json
from pathlib import Path

import pytest

import fennec as fn

ROOT = Path(__file__).parents[1]
EXAMPLE = ROOT / "examples" / "office_floor.json"
EPW = ROOT / "examples" / "weather" / "2020_Milan.epw"


@pytest.fixture(scope="session")
def raw():
    return json.loads(EXAMPLE.read_text())


@pytest.fixture(scope="session")
def project():
    return fn.load(EXAMPLE)


@pytest.fixture(scope="session")
def result(project):
    return fn.run(project)
