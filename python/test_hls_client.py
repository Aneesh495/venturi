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

    def test_missing_media_sequence_starts_at_zero(self):
        playlist = b"#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nfirst.ts\n"
        client = VenturiStreamClient("http://example.invalid")
        with patch.object(client, "_http_get", return_value=(200, {}, playlist)):
            result = client.fetch_hls_media()
        self.assertEqual(result["media_sequence"], 0)
        self.assertEqual(result["segments"], [{"duration": 4.0, "uri": "first.ts"}])

    def test_live_playlist_does_not_take_flags_from_titles_or_comments(self):
        playlist = (b"#EXTM3U\n#EXT-X-TARGETDURATION:4\n"
                    b"# note: #EXT-X-PLAYLIST-TYPE:VOD\n"
                    b"#EXTINF:4,An example of #EXT-X-ENDLIST\nfirst.ts\n")
        client = VenturiStreamClient("http://example.invalid")
        with patch.object(client, "_http_get", return_value=(200, {}, playlist)):
            result = client.fetch_hls_media()
        self.assertFalse(result["is_vod"])
        self.assertFalse(result["concluded"])
        vod = playlist + b"#EXT-X-PLAYLIST-TYPE:VOD\n#EXT-X-ENDLIST\n"
        with patch.object(client, "_http_get", return_value=(200, {}, vod)):
            result = client.fetch_hls_media()
        self.assertTrue(result["is_vod"])
        self.assertTrue(result["concluded"])

    def test_master_reports_exact_version_tag_only(self):
        client = VenturiStreamClient("http://example.invalid")
        master = b"#EXTM3U\n# comment mentions #EXT-X-VERSION:7\n"
        variant = b"#EXT-X-STREAM-INF:BANDWIDTH=800000\nlow/playlist.m3u8\n"
        for tag, expected in ((b"", None), (b"#EXT-X-VERSION:4\n", 4),
                              (b"#EXT-X-VERSION:7\n", 7), (b"#EXT-X-VERSION:12\n", 12)):
            with self.subTest(tag=tag):
                with patch.object(client, "_http_get", return_value=(200, {}, master + tag + variant)):
                    result = client.fetch_hls_master()
                self.assertEqual(result["version"], expected)
                self.assertEqual(result["variants"], [
                    {"info": "BANDWIDTH=800000", "uri": "low/playlist.m3u8"},
                ])
