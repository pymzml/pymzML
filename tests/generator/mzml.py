"""Synthetic mzML files with known contents, for tests.

:func:`write_mzml` writes an mzML file for one file variant and returns, next
to its path, the spectra it contains, so a test can compare what pymzML reads
with what was written.

So far one variant exists: a plain (uncompressed) file with an mzML index,
Thermo native IDs from one controller and LF line endings. The other axes of
the variant grid in issue #441 (containers, index states, native ID formats,
line endings) are added as tests need them.
"""

import base64
import hashlib
import struct
from dataclasses import dataclass
from pathlib import Path

MS_CV_VERSION = "4.1.33"
"""PSI-MS version declared in the cvList; one of the OBO files pymzML bundles."""


@dataclass(frozen=True)
class SyntheticSpectrum:
    """A spectrum as the generator wrote it."""

    native_id: str
    scan_number: int
    ms_level: int
    mz: tuple[float, ...]
    intensity: tuple[float, ...]


@dataclass(frozen=True)
class SyntheticFile:
    """A generated file and the spectra in it, in file order."""

    path: Path
    spectra: tuple[SyntheticSpectrum, ...]


def default_spectra():
    """Five Thermo spectra, MS1 and MS2, with scan numbers 1 to 5.

    Every spectrum has its own peaks, so a test can tell from the arrays alone
    which spectrum it got.
    """
    spectra = []
    for scan_number in range(1, 6):
        ms_level = 1 if scan_number % 2 else 2
        spectra.append(
            SyntheticSpectrum(
                native_id=f"controllerType=0 controllerNumber=1 scan={scan_number}",
                scan_number=scan_number,
                ms_level=ms_level,
                mz=(100.0 + scan_number, 200.5 + scan_number, 300.25 + scan_number),
                intensity=(10.0 * scan_number, 20.0 * scan_number, 5.0),
            )
        )
    return tuple(spectra)


def write_mzml(directory, spectra=None, name="synthetic.mzML"):
    """Write an indexed, plain mzML file into ``directory``.

    Arguments:
        directory (Path): folder to write into, normally pytest's ``tmp_path``.
        spectra (tuple of SyntheticSpectrum): contents; :func:`default_spectra`
            if not given.
        name (str): file name.

    Returns:
        SyntheticFile: the path written and the spectra in it.
    """
    if spectra is None:
        spectra = default_spectra()
    path = Path(directory) / name
    path.write_bytes(_indexed_mzml(spectra))
    return SyntheticFile(path=path, spectra=tuple(spectra))


def _indexed_mzml(spectra):
    document = (_HEADER.format(count=len(spectra), ms_cv_version=MS_CV_VERSION)).encode(
        "utf-8"
    )
    offsets = []
    for position, spectrum in enumerate(spectra):
        document += b"      "
        offsets.append((spectrum.native_id, len(document)))
        document += _spectrum_xml(position, spectrum).encode("utf-8")
    document += _FOOTER.encode("utf-8") + b"  "

    index_list_offset = len(document)
    index = [
        '<indexList count="1">\n',
        '    <index name="spectrum">\n',
        *(
            f'      <offset idRef="{native_id}">{offset}</offset>\n'
            for native_id, offset in offsets
        ),
        "    </index>\n",
        "  </indexList>\n",
        f"  <indexListOffset>{index_list_offset}</indexListOffset>\n",
        "  <fileChecksum>",
    ]
    document += "".join(index).encode("utf-8")
    # SHA-1 from the start of the file to the end of the fileChecksum open tag.
    checksum = hashlib.sha1(document).hexdigest()
    document += f"{checksum}</fileChecksum>\n</indexedmzML>\n".encode("utf-8")
    return document


def _encode_64bit_floats(values):
    return base64.b64encode(struct.pack(f"<{len(values)}d", *values)).decode("ascii")


def _binary_data_array(values, array_param):
    encoded = _encode_64bit_floats(values)
    return (
        f'            <binaryDataArray encodedLength="{len(encoded)}">\n'
        '              <cvParam cvRef="MS" accession="MS:1000523" name="64-bit float"/>\n'
        '              <cvParam cvRef="MS" accession="MS:1000576" name="no compression"/>\n'
        f"              {array_param}\n"
        f"              <binary>{encoded}</binary>\n"
        "            </binaryDataArray>\n"
    )


def _spectrum_xml(position, spectrum):
    spectrum_type = (
        '<cvParam cvRef="MS" accession="MS:1000579" name="MS1 spectrum"/>'
        if spectrum.ms_level == 1
        else '<cvParam cvRef="MS" accession="MS:1000580" name="MSn spectrum"/>'
    )
    mz_array = _binary_data_array(
        spectrum.mz,
        '<cvParam cvRef="MS" accession="MS:1000514" name="m/z array"'
        ' unitCvRef="MS" unitAccession="MS:1000040" unitName="m/z"/>',
    )
    intensity_array = _binary_data_array(
        spectrum.intensity,
        '<cvParam cvRef="MS" accession="MS:1000515" name="intensity array"'
        ' unitCvRef="MS" unitAccession="MS:1000131" unitName="number of counts"/>',
    )
    return (
        f'<spectrum index="{position}" id="{spectrum.native_id}"'
        f' defaultArrayLength="{len(spectrum.mz)}">\n'
        f"        {spectrum_type}\n"
        '        <cvParam cvRef="MS" accession="MS:1000511" name="ms level"'
        f' value="{spectrum.ms_level}"/>\n'
        '        <binaryDataArrayList count="2">\n'
        f"{mz_array}{intensity_array}"
        "        </binaryDataArrayList>\n"
        "      </spectrum>\n"
    )


_HEADER = """\
<?xml version="1.0" encoding="utf-8"?>
<indexedmzML xmlns="http://psi.hupo.org/ms/mzml">
  <mzML version="1.1.0" id="synthetic">
    <cvList count="2">
      <cv id="MS" fullName="Proteomics Standards Initiative Mass Spectrometry Ontology" version="{ms_cv_version}" URI="https://raw.githubusercontent.com/HUPO-PSI/psi-ms-CV/master/psi-ms.obo"/>
      <cv id="UO" fullName="Unit Ontology" URI="http://ontologies.berkeleybop.org/uo.obo"/>
    </cvList>
    <fileDescription>
      <fileContent>
        <cvParam cvRef="MS" accession="MS:1000579" name="MS1 spectrum"/>
        <cvParam cvRef="MS" accession="MS:1000580" name="MSn spectrum"/>
      </fileContent>
      <sourceFileList count="1">
        <sourceFile id="RAW1" name="synthetic.raw" location="file:///synthetic">
          <cvParam cvRef="MS" accession="MS:1000768" name="Thermo nativeID format"/>
          <cvParam cvRef="MS" accession="MS:1000563" name="Thermo RAW format"/>
        </sourceFile>
      </sourceFileList>
    </fileDescription>
    <softwareList count="1">
      <software id="generator" version="1">
        <cvParam cvRef="MS" accession="MS:1000799" name="custom unreleased software tool" value="pymzML test file generator"/>
      </software>
    </softwareList>
    <instrumentConfigurationList count="1">
      <instrumentConfiguration id="IC1">
        <cvParam cvRef="MS" accession="MS:1000031" name="instrument model"/>
      </instrumentConfiguration>
    </instrumentConfigurationList>
    <dataProcessingList count="1">
      <dataProcessing id="generation">
        <processingMethod order="0" softwareRef="generator">
          <cvParam cvRef="MS" accession="MS:1000544" name="Conversion to mzML"/>
        </processingMethod>
      </dataProcessing>
    </dataProcessingList>
    <run id="synthetic" defaultInstrumentConfigurationRef="IC1" defaultSourceFileRef="RAW1">
      <spectrumList count="{count}" defaultDataProcessingRef="generation">
"""

_FOOTER = """\
      </spectrumList>
    </run>
  </mzML>
"""
