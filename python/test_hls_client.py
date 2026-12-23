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

    def test_initialization_map_uri_can_follow_other_attributes(self):
        playlist = (b"#EXTM3U\n#EXT-X-TARGETDURATION:4\n"
                    b'#EXT-X-MAP:BYTERANGE="680@0",URI="init,main.mp4"\n'
                    b"#EXTINF:4,\nfirst.m4s\n")
        client = VenturiStreamClient("http://example.invalid")
        with patch.object(client, "_http_get", return_value=(200, {}, playlist)):
            result = client.fetch_hls_media()
        self.assertEqual(result["init_uri"], "init,main.mp4")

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

    def test_media_uri_can_follow_comments_and_a_byte_range(self):
        playlist = (b"#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\n"
                    b"# label from origin\n#EXT-X-BYTERANGE:50@0\nshared.m4s\n"
                    b"#EXTINF:4,\n#EXT-X-BYTERANGE:50@50\nshared.m4s\n")
        client = VenturiStreamClient("http://example.invalid")
        with patch.object(client, "_http_get", return_value=(200, {}, playlist)):
            result = client.fetch_hls_media()
        self.assertEqual(result["segments"], [
            {"duration": 4.0, "uri": "shared.m4s"},
            {"duration": 4.0, "uri": "shared.m4s"},
        ])

    def test_master_ignores_comment_before_variant_uri(self):
        playlist = (b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=800000\n"
                    b"# independent rendition note\nlow/playlist.m3u8\n"
                    b"#EXT-X-STREAM-INF:BANDWIDTH=1600000\nhigh/playlist.m3u8\n")
        client = VenturiStreamClient("http://example.invalid")
        with patch.object(client, "_http_get", return_value=(200, {}, playlist)):
            result = client.fetch_hls_master()
        self.assertEqual([variant["uri"] for variant in result["variants"]],
                         ["low/playlist.m3u8", "high/playlist.m3u8"])

    def test_truncated_segment_never_uses_another_segment_or_endlist_as_uri(self):
        playlist = (b"#EXTM3U\n#EXTINF:4,missing\n#EXTINF:3,valid\n"
                    b"good.m4s\n#EXTINF:2,missing\n#EXT-X-ENDLIST\n")
        client = VenturiStreamClient("http://example.invalid")
        with patch.object(client, "_http_get", return_value=(200, {}, playlist)):
            result = client.fetch_hls_media()
        self.assertEqual(result["segments"], [
            {"duration": 4.0, "uri": ""},
            {"duration": 3.0, "uri": "good.m4s"},
            {"duration": 2.0, "uri": ""},
        ])

    def test_duration_must_be_finite_and_nonnegative(self):
        client = VenturiStreamClient("http://example.invalid")
        for duration in ("nan", "inf", "-inf", "-0.1", "1e999"):
            with self.subTest(duration=duration):
                body = f"#EXTM3U\n#EXT-X-TARGETDURATION:5\n#EXTINF:{duration},\npart.m4s\n".encode()
                with patch.object(client, "_http_get", return_value=(200, {}, body)):
                    with self.assertRaisesRegex(ValueError, "segment duration"):
                        client.fetch_hls_media()
