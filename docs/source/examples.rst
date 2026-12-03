Examples and Advanced Usage
============================

.. toctree::
    :maxdepth: 1

    index_gzip
    custom_fileclass
    example_scripts

Read source file metadata
-------------------------

The reader keeps the mzML ``fileDescription`` XML element in
``reader.info["file_description_element"]`` when the file provides it.
Use the standard mzML XML namespace to find source files and file-level
CV terms without opening the file a second time. When looking for CV terms
specific to a source file, call ``source.findall("mzml:cvParam", namespace)``
inside the source-file loop.

.. code-block:: python

    from pymzml.run import Reader

    namespace = {"mzml": "http://psi.hupo.org/ms/mzml"}

    with Reader("example.mzML") as reader:
        description = reader.info.get("file_description_element")
        if description is not None:
            for source in description.findall("mzml:sourceFileList/mzml:sourceFile", namespace):
                print(source.get("name"))
            for parameter in description.findall("mzml:fileContent/mzml:cvParam", namespace):
                print(parameter.get("accession"), parameter.get("name"))
