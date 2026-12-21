"""Check that a valid fragment actually belongs to the requested track."""
import struct
import unittest

from venturi_sdk.validator import IsobmffValidator


def box(fourcc, payload):
    return struct.pack(">I4s", 8 + len(payload), fourcc) + payload


def fragment(track_id):
    full_header = bytes(4)
    tfhd = box(b"tfhd", full_header + struct.pack(">I", track_id))
    mfhd = box(b"mfhd", full_header + struct.pack(">I", 7))
    return box(b"moof", mfhd + box(b"traf", tfhd)) + box(b"mdat", b"payload")


class FragmentTrackIdTest(unittest.TestCase):
    def test_matching_track_and_unspecified_track_both_work(self):
        data = fragment(7)
        for expected in (7, None):
            with self.subTest(expected=expected):
                report = IsobmffValidator.validate_media_segment(data, expected_track_id=expected)
                self.assertEqual(report["mdat_payload_size"], 7)

    def test_valid_fragment_of_another_track_does_not_pass(self):
        with self.assertRaisesRegex(AssertionError, "Expected track ID 9, found 7"):
            IsobmffValidator.validate_media_segment(fragment(7), expected_track_id=9)
