"""Synthetic mzML files with known contents, for tests.

:func:`write_mzml` writes an mzML file for one file variant and returns, next
to its path, the spectra it contains, so a test can compare what pymzML reads
with what was written.

Every container is written (issue #444): plain, gzip, indexed gzip (GSGR
index) and in-memory bytes, each optionally as a single-line document. The
mzML index is present, absent or malformed (issue #445). Every file has Thermo
native IDs from one controller and LF line endings. The other axes of the
variant grid in issue #441 (GSGR index states, native ID formats, line
endings) are added as tests need them.

A deliberately broken file (a malformed mzML index) is labelled with
``SyntheticFile.schema_valid`` false and is exempt from schema validation.
"""

import base64
import gzip
import hashlib
import io
import itertools
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

CONTAINERS = ("plain", "gzip", "indexed_gzip", "bytes")
"""Every container :func:`write_mzml` writes."""

MZML_INDEX_STATES = ("present", "absent", "malformed")
"""Every mzML index state :func:`write_mzml` writes.

``"absent"`` writes a plain ``mzML`` document without the ``indexedmzML``
wrapper. ``"malformed"`` writes an index in which every offset is the first
spectrum's, a silent failure some converters show (see the comment in
``StandardMzml._build_index``); the index still names every spectrum.
"""

MS_CV_VERSION = "4.1.33"
"""PSI-MS version declared in the cvList; one of the OBO files pymzML bundles."""


@dataclass(frozen=True)
class SyntheticSpectrum:
    """A spectrum as the generator wrote it."""

    native_id: str
    ms_level: int
    mz: tuple[float, ...]
    intensity: tuple[float, ...]


@dataclass(frozen=True)
class SyntheticFile:
    """A generated file and the spectra in it, in file order.

    ``path`` is ``None`` for the ``"bytes"`` container, which is never written
    to disk; ``content`` is the file's bytes as written, for every container.
    ``mzml_index`` is one of :data:`MZML_INDEX_STATES`.
    """

    path: Path | None
    content: bytes
    spectra: tuple[SyntheticSpectrum, ...]
    mzml_index: str = "present"

    @property
    def schema_valid(self):
        """Whether the file is meant to pass mzML schema validation.

        False for deliberately broken files (a malformed mzML index), which
        the generator's schema tests leave out.
        """
        return self.mzml_index != "malformed"

    def source(self):
        """What to open with ``pymzml.run.Reader``.

        The path for a file on disk, a new ``io.BytesIO`` (positioned at the
        start) for in-memory bytes.
        """
        if self.path is None:
            return io.BytesIO(self.content)
        return self.path


def _spectra():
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
                ms_level=ms_level,
                mz=(100.0 + scan_number, 200.5 + scan_number, 300.25 + scan_number),
                intensity=(10.0 * scan_number, 20.0 * scan_number, 5.0),
            )
        )
    return tuple(spectra)


def write_mzml(
    directory,
    container="plain",
    single_line=False,
    mzml_index="present",
    spectrum_list_count=None,
):
    """Write an mzML file into ``directory``.

    Arguments:
        directory (Path): folder to write into, normally pytest's ``tmp_path``.
        container (str): one of :data:`CONTAINERS`. ``"plain"`` writes
            ``synthetic.mzML``, ``"gzip"`` writes it gzip-compressed as
            ``synthetic.mzML.gz``, ``"indexed_gzip"`` writes it as
            ``synthetic.mzML.gz`` with a GSGR index (see :func:`_indexed_gzip`)
            and ``"bytes"`` writes nothing: use :meth:`SyntheticFile.source`.
        single_line (bool): write the mzML document without line breaks.
        mzml_index (str): one of :data:`MZML_INDEX_STATES`.
        spectrum_list_count (int or None): the spectrum count declared in the header
            (``<spectrumList count>``). Defaults to the number of spectra
            written; pass another number for a deliberately inconsistent file.

    Returns:
        SyntheticFile: the path written, the file's bytes and the spectra.
    """
    if mzml_index not in MZML_INDEX_STATES:
        raise ValueError(f"unknown mzML index state: {mzml_index!r}")
    spectra = _spectra()
    if spectrum_list_count is None:
        spectrum_list_count = len(spectra)
    document, spectrum_starts = _mzml_document(
        spectra,
        spectrum_list_count,
        single_line=single_line,
        mzml_index=mzml_index,
    )
    if container == "plain":
        name, content = "synthetic.mzML", document
    elif container == "gzip":
        name, content = "synthetic.mzML.gz", gzip.compress(document, mtime=0)
    elif container == "indexed_gzip":
        name = "synthetic.mzML.gz"
        content = _indexed_gzip(document, spectrum_starts, spectra)
    elif container == "bytes":
        return SyntheticFile(
            path=None, content=document, spectra=spectra, mzml_index=mzml_index
        )
    else:
        raise ValueError(f"unknown container: {container!r}")
    path = Path(directory) / name
    path.write_bytes(content)
    return SyntheticFile(
        path=path, content=content, spectra=spectra, mzml_index=mzml_index
    )


def _mzml_document(
    spectra, spectrum_list_count, single_line=False, mzml_index="present"
):
    """The mzML document, and the byte offset of each spectrum in it.

    With ``single_line``, every line break and the indentation after it are
    left out, so the whole document is one line (as some converters write it,
    issue #370). Offsets and checksum are computed on the bytes as written.
    Without an mzML index (``mzml_index="absent"``) the root element is
    ``mzML``; otherwise it is ``indexedmzML``, followed by the index.
    """

    def layout(text):
        return re.sub(r"\n *", "", text) if single_line else text

    indexed = mzml_index != "absent"
    header = _HEADER if indexed else _UNINDEXED_HEADER
    indent = "" if single_line else "      "

    document = layout(
        header.format(count=spectrum_list_count, ms_cv_version=MS_CV_VERSION)
    ).encode("utf-8")
    offsets = []
    for position, spectrum in enumerate(spectra):
        document += indent.encode("utf-8")
        offsets.append((spectrum.native_id, len(document)))
        document += layout(_spectrum_xml(position, spectrum)).encode("utf-8")
    spectrum_starts = [offset for _, offset in offsets]
    if not indexed:
        document += layout(_FOOTER).encode("utf-8")
        return document, spectrum_starts
    document += layout(_FOOTER + "  ").encode("utf-8")

    if mzml_index == "malformed":
        offsets = [(native_id, spectrum_starts[0]) for native_id, _ in offsets]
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
    document += layout("".join(index)).encode("utf-8")
    # SHA-1 from the start of the file to the end of the fileChecksum open tag.
    checksum = hashlib.sha1(document).hexdigest()
    document += layout(f"{checksum}</fileChecksum>\n</indexedmzML>\n").encode("utf-8")
    return document, spectrum_starts


GSGR_WIDTH = 8
"""Characters per GSGR identifier and per offset, as ``index_gzip`` writes."""

GZIP_HEADER_LENGTH = 10
"""Bytes in a gzip member header without optional fields (RFC 1952)."""


def _indexed_gzip(document, spectrum_starts, spectra):
    """``document`` as an indexed gzip file in the GSGR format.

    Laid out as ``pymzml.utils.utils.index_gzip`` lays out a converted mzML
    file, but written here from the format description in
    ``pymzml/utils/GSGW.py`` so the generator doesn't depend on pymzML:

    - one gzip member per block: ``Head`` (everything before the first
      spectrum), one per spectrum, keyed by its scan number, and ``junk``
      (everything after the last spectrum);
    - the first member's header carries the index in its comment field
      (FCOMMENT set): ``FU\x01``, the identifier and offset widths, then
      each identifier and the file offset of its block's deflate data,
      right-aligned and padded with ``\xac``, ended by ``\x00``.

    Standard gzip readers skip the comment, so the file also decompresses as
    an ordinary multi-member gzip file.
    """
    closing_tag = b"</spectrum>"
    spectrum_end = document.index(closing_tag, spectrum_starts[-1]) + len(closing_tag)
    boundaries = [0, *spectrum_starts, spectrum_end, len(document)]
    identifiers = [
        "Head",
        *(spectrum.native_id.rsplit("=", 1)[1] for spectrum in spectra),
        "junk",
    ]
    blocks = [document[start:end] for start, end in itertools.pairwise(boundaries)]

    def header(comment=b""):
        flags = 0x10 if comment else 0x00
        # ID1 ID2 CM FLG MTIME(0) XFL OS(unknown)
        return b"\x1f\x8b\x08" + bytes([flags]) + b"\x00" * 4 + b"\x00\xff" + comment

    def member_body(block):
        compressor = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        deflated = compressor.compress(block) + compressor.flush()
        return deflated + struct.pack("<LL", zlib.crc32(block), len(block))

    def pad(value):
        return str(value).rjust(GSGR_WIDTH, "\xac").encode("latin-1")

    # The comment's length doesn't depend on the offset values (fixed width),
    # so the first member's header length is known before the offsets are:
    # magic bytes and version (3), the two widths (2), the entries, b"\x00".
    comment_length = 3 + 2 + len(blocks) * 2 * GSGR_WIDTH + 1
    position = GZIP_HEADER_LENGTH + comment_length
    offsets = []
    bodies = []
    for block in blocks:
        offsets.append(position)
        body = member_body(block)
        bodies.append(body)
        position += GZIP_HEADER_LENGTH + len(body)
    comment = (
        b"FU\x01"
        + bytes([GSGR_WIDTH, GSGR_WIDTH])
        + b"".join(pad(i) + pad(o) for i, o in zip(identifiers, offsets))
        + b"\x00"
    )
    assert len(comment) == comment_length
    members = [header(comment) + bodies[0]]
    members += [header() + body for body in bodies[1:]]
    return b"".join(members)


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
        <cvParam cvRef="MS" accession="MS:1001911" name="Q Exactive"/>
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

# The unindexed document's start: mzML is the root element.
_UNINDEXED_HEADER = _HEADER.replace(
    '<indexedmzML xmlns="http://psi.hupo.org/ms/mzml">\n  <mzML version="1.1.0"',
    '<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0"',
)
assert _UNINDEXED_HEADER != _HEADER

_FOOTER = """\
      </spectrumList>
    </run>
  </mzML>
"""
