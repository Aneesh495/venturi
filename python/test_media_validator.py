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


class BoxBoundsTest(unittest.TestCase):
    def test_truncated_headers_rejected_at_every_container_depth(self):
        for suffix in (b"x", b"1234567", struct.pack(">I4s", 1, b"free"),
                       struct.pack(">I4s", 1, b"free") + bytes(7)):
            for data in (box(b"free", b"ok") + suffix, box(b"moov", suffix)):
                with self.subTest(data=data), self.assertRaisesRegex(ValueError, "Truncated"):
                    IsobmffValidator.parse_boxes(data)

    def test_complete_extended_and_to_end_boxes(self):
        extended = struct.pack(">I4sQ", 1, b"free", 18) + b"ok"
        tail = struct.pack(">I4s", 0, b"mdat") + b"abc"
        self.assertEqual([b.payload for b in IsobmffValidator.parse_boxes(extended + tail)],
                         [b"ok", b"abc"])
