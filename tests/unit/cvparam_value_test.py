"""Types of the values ``Spectrum.get`` returns for cvParams."""

from xml.etree import ElementTree

import pytest

from pymzml.spec import Spectrum

SPECTRUM = """
<spectrum xmlns="http://psi.hupo.org/ms/mzml" id="scan=1" index="0" defaultArrayLength="0">
  <cvParam accession="MS:1000511" name="ms level" value="2"/>
  <cvParam accession="MS:1000616" name="preset scan configuration" value="01"/>
</spectrum>
"""


# the two OBO releases spell the value type differently
@pytest.mark.parametrize("obo_version", ["4.1.3", "4.1.180"])
@pytest.mark.parametrize("key", ["MS:1000616", "preset scan configuration"])
def test_value_of_a_string_term_stays_a_string(obo_version, key):
    spectrum = Spectrum(ElementTree.fromstring(SPECTRUM), obo_version=obo_version)

    assert spectrum.get(key) == "01"
    assert spectrum.get("MS:1000511") == 2.0
