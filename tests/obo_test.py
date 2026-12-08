#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Part of pymzml test cases
"""

import sys
import os

sys.path.append(os.path.abspath("."))
import unittest
import gzip
from importlib.resources import files


class TestRound(unittest.TestCase):
    def _check_rounding(self, test, expected):
        assert round(test) == expected

    def test_rounding(self):
        for x, y in [(1, 1), (1.9, 2)]:
            yield self._check_rounding, x, y


class TestOboVersion(unittest.TestCase):
    """
    Test that all obo filenames match the version contained

    """

    def setUp(self):
        self.obo_files = [
            resource
            for resource in files("pymzml").joinpath("obo").iterdir()
            if resource.name.startswith("psi-ms")
            and resource.name.endswith(".obo.gz")
            and resource.is_file()
        ]
        self.assertTrue(self.obo_files, "No bundled PSI-MS ontology files found")

    def _check_version(self, a, b):
        assert a == b

    def _get_file_version(self, resource):
        v = ""
        with resource.open("rb") as raw, gzip.open(raw, "rb") as f:
            for line in f:
                if line.decode().strip().startswith("data-version"):
                    v = line.decode().split(":")[-1].strip()
                if line.decode().startswith("remark: version"):
                    v = line.decode().split(":")[-1].strip()
                    break
        return v

    def test_version(self):
        for resource in self.obo_files:
            v = self._get_file_version(resource)
            _v = resource.name[7:-7].strip()
            self._check_version(v, _v)


if __name__ == "__main__":
    unittest.main(verbosity=3)
