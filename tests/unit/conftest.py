import json
import sys
from pathlib import Path

import pytest
from PIL import Image

TESTS = Path(__file__).resolve().parent.parent
FIXTURES = TESTS / 'unit' / 'fixtures'
sys.path.insert(0, str(TESTS))


@pytest.fixture
def load():
    return lambda name: Image.open(FIXTURES / name).convert('RGB')


def expected():
    data = json.loads((FIXTURES / 'expected.json').read_text())
    data.pop('_doc')
    return data
