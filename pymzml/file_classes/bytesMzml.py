#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interface for binary streams of uncompressed mzML.

@author: Sylvain Le Bon
"""

import io
from io import TextIOWrapper

from .. import regex_patterns
from .standardMzml import StandardMzml


class _BytesView(io.BufferedIOBase):
    """Non-owning seekable binary view over an in-memory stream."""

    def __init__(self, binary):
        self._binary = binary
        self._pos = 0
        self._closed = False

    @property
    def closed(self):
        return self._closed

    def readable(self):
        if self._closed:
            raise ValueError("I/O operation on closed file.")
        return True

    def seekable(self):
        if self._closed:
            raise ValueError("I/O operation on closed file.")
        return True

    def close(self):
        # Leave the caller-owned stream open.
        self._closed = True

    def tell(self):
        if self._closed:
            raise ValueError("I/O operation on closed file.")
        return self._pos

    def seek(self, offset, whence=io.SEEK_SET):
        if self._closed or self._binary.closed:
            raise ValueError("I/O operation on closed file.")
        if whence == io.SEEK_SET:
            new_pos = offset
        elif whence == io.SEEK_CUR:
            new_pos = self._pos + offset
        elif whence == io.SEEK_END:
            saved = self._binary.tell()
            try:
                end_pos = self._binary.seek(0, io.SEEK_END)
            finally:
                self._binary.seek(saved)
            new_pos = end_pos + offset
        else:
            raise ValueError(f"invalid whence ({whence}, should be 0, 1 or 2)")
        if new_pos < 0:
            raise ValueError(f"negative seek position {new_pos}")
        self._pos = new_pos
        return self._pos

    def read(self, size=-1):
        if self._closed:
            raise ValueError("I/O operation on closed file.")
        self._binary.seek(self._pos)
        data = self._binary.read(size)
        self._pos = self._binary.tell()
        return data

    def read1(self, size=-1):
        return self.read(size)

    def readline(self, size=-1):
        if self._closed:
            raise ValueError("I/O operation on closed file.")
        self._binary.seek(self._pos)
        data = self._binary.readline(size)
        self._pos = self._binary.tell()
        return data


class BytesMzml(StandardMzml):
    def __init__(
        self, binary, encoding, build_index_from_scratch=False, index_regex=None
    ):
        """
        Initalize Wrapper object for standard mzML files.

        Arguments:
            binary (BytesIO) : binary stream of the mzML file
            encoding (str)   : encoding of the file
        """
        self.index_regex = index_regex
        self.binary = binary
        self.file_handler = self.get_file_handler(encoding)
        self.offset_dict = {}
        self.spec_open = regex_patterns.SPECTRUM_OPEN_PATTERN
        self.spec_close = regex_patterns.SPECTRUM_CLOSE_PATTERN

        self.seek_list = self._read_extremes()
        self._build_index(from_scratch=build_index_from_scratch)

    def get_binary_file_handler(self):
        return _BytesView(self.binary)

    def get_file_handler(self, encoding):
        return TextIOWrapper(_BytesView(self.binary), encoding=encoding, newline="")
