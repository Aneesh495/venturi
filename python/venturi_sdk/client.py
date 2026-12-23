"""
Venturi Edge Streaming HTTP Client for HLS and DASH.
Copyright (C) 2026 Aneesh Krishna.
See LICENSE for copyright and license details.
"""

import re
import math
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from typing import Dict, List, Any, Optional, Tuple


_HLS_ATTRIBUTE = re.compile(r'(?:^|,)([A-Z0-9-]+)=("[^"]*"|[^,]*)')


def _hls_uri_entries(lines: List[str], marker: str):
    """Pair an HLS declaration with a URI line rather than a comment or tag."""
    pending = None
    for line in lines:
        if line.startswith(marker):
            if pending is not None:
                yield pending, ""
            pending = line[len(marker):]
        elif line == "#EXT-X-ENDLIST":
            if pending is not None:
                yield pending, ""
            pending = None
        elif pending is not None and not line.startswith("#"):
            yield pending, line
            pending = None
    if pending is not None:
        yield pending, ""


class VenturiStreamClient:
    """Client for probing, fetching, and validating Venturi HTTP/1.1 media streams."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def _http_get(self, path: str, headers: Optional[Dict[str, str]] = None) -> Tuple[int, Dict[str, str], bytes]:
        url = f"{self.base_url}/{path.lstrip('/')}"
        req = urllib.request.Request(url, headers=headers or {})
        try:
            with urllib.request.urlopen(req) as resp:
                status = resp.status
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                body = resp.read()
                return status, resp_headers, body
        except urllib.error.HTTPError as e:
            resp_headers = {k.lower(): v for k, v in e.headers.items()}
            body = e.read()
            return e.code, resp_headers, body

    def fetch_hls_master(self, path: str = "master.m3u8") -> Dict[str, Any]:
        """Fetches and parses an RFC 8216 HLS Multivariant Master Playlist."""
        status, headers, body = self._http_get(path)
        if status != 200:
            raise RuntimeError(f"Failed to fetch HLS master: HTTP {status}")

        text = body.decode("utf-8")
        lines = [line.strip() for line in text.split("\n") if line.strip()]

        version = None
        version_prefix = "#EXT-X-VERSION:"
        for line in lines:
            if line.startswith(version_prefix):
                value = line[len(version_prefix):]
                if 1 <= len(value) <= 20 and value.isascii() and value.isdecimal():
                    version = int(value) or None
                break

        variants = [
            {"info": info, "uri": uri}
            for info, uri in _hls_uri_entries(lines, "#EXT-X-STREAM-INF:")
        ]

        return {
            "status": status,
            "raw_text": text,
            "version": version,
            "variants": variants
        }

    def fetch_hls_media(self, path: str = "stream.m3u8") -> Dict[str, Any]:
        """Fetches and parses an RFC 8216 HLS Media Playlist."""
        status, headers, body = self._http_get(path)
        if status != 200:
            raise RuntimeError(f"Failed to fetch HLS media playlist: HTTP {status}")

        text = body.decode("utf-8")
        lines = [line.strip() for line in text.split("\n") if line.strip()]

        segments = []
        for info, uri in _hls_uri_entries(lines, "#EXTINF:"):
            duration = float(info.split(",", 1)[0])
            if not math.isfinite(duration) or duration < 0:
                raise ValueError("Invalid HLS segment duration: expected finite, nonnegative seconds")
            segments.append({"duration": duration, "uri": uri})
        init_uri = None
        target_duration = 0
        media_sequence = 0
        is_vod = "#EXT-X-PLAYLIST-TYPE:VOD" in lines

        for line in lines:
            if line.startswith("#EXT-X-TARGETDURATION:"):
                target_duration = int(line.split(":")[1])
            elif line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
                media_sequence = int(line.split(":")[1])
            elif line.startswith("#EXT-X-MAP:"):
                attributes = line[len("#EXT-X-MAP:"):]
                for name, value in _HLS_ATTRIBUTE.findall(attributes):
                    if name == "URI" and value.startswith('"') and value.endswith('"'):
                        init_uri = value[1:-1]
                        break

        return {
            "status": status,
            "is_vod": is_vod,
            "target_duration": target_duration,
            "media_sequence": media_sequence,
            "init_uri": init_uri,
            "segments": segments,
            "concluded": "#EXT-X-ENDLIST" in lines
        }

    def fetch_dash_mpd(self, path: str = "manifest.mpd") -> Dict[str, Any]:
        """Fetches and parses an ISO/IEC 23009-1 DASH MPD XML manifest."""
        status, headers, body = self._http_get(path)
        if status != 200:
            raise RuntimeError(f"Failed to fetch DASH MPD: HTTP {status}")

        root = ET.fromstring(body.decode("utf-8"))
        # Strip XML namespaces for simplified traversal
        for elem in root.iter():
            if "}" in elem.tag:
                elem.tag = elem.tag.split("}", 1)[1]

        mpd_type = root.attrib.get("type", "static")
        duration = root.attrib.get("mediaPresentationDuration", "")

        adaptation_sets = []
        for period in root.findall("Period"):
            for adapt in period.findall("AdaptationSet"):
                content_type = adapt.attrib.get("contentType", "")
                mime_type = adapt.attrib.get("mimeType", "")
                reps = []
                for rep in adapt.findall("Representation"):
                    reps.append({
                        "id": rep.attrib.get("id"),
                        "bandwidth": int(rep.attrib.get("bandwidth", 0)),
                        "width": int(rep.attrib.get("width", 0)) if "width" in rep.attrib else None,
                        "height": int(rep.attrib.get("height", 0)) if "height" in rep.attrib else None,
                        "codecs": rep.attrib.get("codecs", "")
                    })
                adaptation_sets.append({
                    "content_type": content_type,
                    "mime_type": mime_type,
                    "representations": reps
                })

        return {
            "status": status,
            "type": mpd_type,
            "duration": duration,
            "adaptation_sets": adaptation_sets
        }

    def fetch_byte_range(self, path: str, start: int, end: int) -> Tuple[int, bytes, str]:
        """Performs an RFC 7233 Byte-Range request against the edge server."""
        headers = {"Range": f"bytes={start}-{end}"}
        status, resp_headers, body = self._http_get(path, headers)
        content_range = resp_headers.get("content-range", "")
        return status, body, content_range
