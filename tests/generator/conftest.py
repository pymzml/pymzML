"""The mzML 1.1 schemas the generator tests validate against."""

from pathlib import Path

import pytest
from lxml import etree

SCHEMA_DIR = Path(__file__).parent / "schema"


@pytest.fixture(scope="session")
def indexed_mzml_schema():
    return etree.XMLSchema(etree.parse(SCHEMA_DIR / "mzML1.1.2_idx.xsd"))


@pytest.fixture(scope="session")
def mzml_schema():
    return etree.XMLSchema(etree.parse(SCHEMA_DIR / "mzML1.1.0.xsd"))
