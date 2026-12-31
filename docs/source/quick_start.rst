.. _quick-start:

Quick Start
===========

Parsing a mzML file and setting measured precision
--------------------------------------------------


.. autofunction:: simple_parser.main
	:noindex:

.. include:: code_inc/simple_parser.inc


Seeking in a mzML file
----------------------

One of the features of pymzML is the ability to (create) and read
indexed gzip which allows mzML file sizes to reach the levels of the original
RAW format. The interface to random access into a mzML file is implemented
by the magic get function in pymzMLs run class.

Alternatively, pymzML can also rapidly seek into any uncompressed mzML file,
no matter if an index was included into the file or not.

.. code-block:: python

    #!/usr/bin/env python
    import pymzml

    run = pymzml.run.Reader( 'tests/data/BSA1.mzML.gz' )
    spectrum_with_scan_number_2540 = run[ 2540 ]

An integer key is a **scan number**: the number at the end of the spectrum's
native ID (the ``id`` attribute of the spectrum element), for example 42 in
``controllerType=0 controllerNumber=1 scan=42``. It is not the spectrum's
position in the file: ``run[1]`` is the spectrum with scan number 1, not the
second spectrum. The spectra in ``BSA1.mzML.gz`` have native IDs from
``spectrum=1011`` on, so ``run[2540]`` returns ``spectrum=2540``.


Reading mzML indices with a custom regular expression
------------------------------------------------------

When reading mzML files with indices wich is not an integer or contains "scan=1" or similar,
you can set a custom regex to parse the index when initializing the reader.

Say for example you have an index as in the example file Manuels_customs_ids.mzML:
    <offset idRef="ManuelsCustomID=1 diesdas">4026</offset>

.. code-block:: python

    #!/usr/bin/env python
    import pymzml
    import re

    index_re = re.compile(
        b'.*idRef="ManuelsCustomID=(?P<ID>.*) diesdas">(?P<offset>[0-9]*)</offset>'
    )
    run = pymzml.run.Reader(your_file_path, index_regex=index_re)
    spec_1 = run[1]

The regular expression has to contain a group called ID and a group called offset.
Also be aware that your regex need to be a byte string.


Reading the mzML header (fileDescription)
------------------------------------------

Metadata of the mzML header can be read without parsing the file again with
another XML library.
:py:attr:`pymzml.run.Reader.file_description` returns the contents of the
``<fileDescription>`` element as plain dictionaries, and
:py:attr:`pymzml.run.Reader.source_files` is a shortcut for its
``source_files`` entry.

.. code-block:: python

    import pymzml

    run = pymzml.run.Reader("tests/data/example.mzML")
    source_file = run.source_files[0]
    print(source_file["name"])       # exp105-01-ds5562-Pos.raw
    print(source_file["location"])   # file:///C:/Xcalibur/data/exp105

    # CVParams of <fileDescription><fileContent>, in file order
    print(run.file_description["cv_params"])
    # [{'cvRef': 'MS', 'accession': 'MS:1000579', 'name': 'MS1 spectrum', 'value': ''}]

Values are the strings from the file. Each ``cvParam`` is a dict of its XML
attributes, so only the attributes present in the file appear in it. A file
without ``<fileDescription>`` returns ``None`` from
:py:attr:`~pymzml.run.Reader.file_description` and an empty list from
:py:attr:`~pymzml.run.Reader.source_files`. Changing the returned dict does not
change the reader or the file. See the property documentation for the full
structure, including ``user_params``, ``param_group_refs`` and ``contacts``.
