import unittest
from unittest.mock import patch

from venturi_sdk import VenturiStreamClient


class HlsClientTest(unittest.TestCase):
    def test_optional_title_is_not_part_of_the_segment_duration(self):
        playlist = (
            "#EXTM3U\n"
            "#EXT-X-TARGETDURATION:5\n"
            "#EXT-X-MEDIA-SEQUENCE:18\n"
            "#EXTINF:4.25,Chapter 1: opening, part A\n"
            "first.m4s\n"
            "#EXTINF:3,\n"
            "second.m4s\n"
            "#EXT-X-ENDLIST\n"
        )
        client = VenturiStreamClient("http://example.invalid")
        with patch.object(client, "_http_get", return_value=(200, {}, playlist.encode())) as get:
            result = client.fetch_hls_media("archive.m3u8")
        get.assert_called_once_with("archive.m3u8")
        self.assertEqual(result["segments"], [
            {"duration": 4.25, "uri": "first.m4s"},
            {"duration": 3.0, "uri": "second.m4s"},
        ])
        self.assertEqual(result["media_sequence"], 18)
        self.assertTrue(result["concluded"])
