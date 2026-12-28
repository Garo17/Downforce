"""The Adelaide asset cache is disposable and never stores live game state."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from downforce.grid_cache import GridCache, model


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cache = GridCache(self.root, "one")

    def test_round_trip_and_isolation(self):
        data = np.arange(30, dtype="f4").reshape(3, 10)
        build = Mock(return_value=data)
        self.cache.array("body", build)
        data[:] = -5
        loaded = self.cache.array("body", build)
        self.assertEqual(loaded[0, 0], 0)
        loaded[:] = -1
        self.assertEqual(self.cache.array("body", build)[0, 0], 0)
        build.assert_called_once()
        self.assertIsNone(GridCache(self.root, "changed").load("body", 1))
        self.assertIsNone(self.cache.load("body", 2))

    def test_invalid_write_and_incomplete_entries_fall_back(self):
        path = self.root / "body.npz"
        path.write_bytes(b"PK\x03\x04incomplete")
        data = np.zeros((9, 10), "f4")
        np.testing.assert_array_equal(self.cache.array("body", lambda: data), data)
        # A regular file cannot be used as a cache directory.
        failed = GridCache(path, "two")
        np.testing.assert_array_equal(failed.array("body", lambda: data), data)
        self.assertIsNone(failed.folder)

    def test_pose_parts(self):
        legs, head = np.zeros((3, 10), "f4"), np.ones((6, 10), "f4")
        gpu = SimpleNamespace(grid_cache=self.cache)
        build = Mock(return_value=(legs, head))
        model(gpu, "person", build, 7, count=2)
        a, b = model(gpu, "person", build, 7, count=2)
        np.testing.assert_array_equal(a, legs)
        np.testing.assert_array_equal(b, head)
        build.assert_called_once_with(7)
        model(SimpleNamespace(), "person", build, 8, count=2)
        build.assert_called_with(8)
