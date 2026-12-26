#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interface for binary streams of uncompressed mzML.

@author: Sylvain Le Bon
"""

import codecs
from io import BytesIO

from .standardMzml import StandardMzml


class BytesMzml(StandardMzml):
    def __init__(
        self, binary, encoding, build_index_from_scratch=False, index_regex=None
    ):
        """
        Initalize Wrapper object for in-memory mzML files.

        Arguments:
            binary (io.BytesIO) : in-memory mzML file
            encoding (str)      : encoding of the file
        """
        self.binary = binary
        super().__init__(
            None, encoding, build_index_from_scratch, index_regex=index_regex
        )

    def get_binary_file_handler(self):
        # Always a new stream, so that closing it or moving its position affects
        # neither the stream passed in by the user nor a running iteration.
        # The streams share the data until one of them is written to.
        return BytesIO(self.binary.getvalue())

    def get_file_handler(self, encoding):
        return codecs.getreader(encoding)(self.get_binary_file_handler())
