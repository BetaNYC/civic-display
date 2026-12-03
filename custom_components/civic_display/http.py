"""The picture URL the X4 downloads: GET /api/civic_display/<device_token>/image.png (or .jpg).

- No Home Assistant login (the X4 can't hold one). The long random token in the URL is the lock;
  rotate it from the options flow.
- Unknown token, a wrong file name, or (with local_only on) a caller that isn't on the home network:
  404, so the URL's existence is never confirmed.
- Cache-Control: no-cache, plus an ETag (SHA-256 of the bytes): If-None-Match gets 304.
"""
from __future__ import annotations

import secrets
from ipaddress import ip_address

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.network import is_cloud_connection
from homeassistant.util.network import is_local

from .const import CONF_LOCAL_ONLY, DOMAIN

FILENAMES = ("image.png", "image.jpg", "image.jpeg")


def request_is_local(hass: HomeAssistant, request: web.Request) -> bool:
    """The webhook component's own test: not through Nabu Casa, and from a private/loopback address.
    Note: Tailscale IPv4 (the 100.64/10 range) is not local; Tailscale IPv6 is. The token is the real lock."""
    if is_cloud_connection(hass) or request.remote is None:
        return False
    try:
        return is_local(ip_address(request.remote))
    except ValueError:
        return False


class CivicDisplayImageView(HomeAssistantView):
    url = "/api/civic_display/{token}/{filename}"
    name = "api:civic_display:image"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    def _find(self, token: str):
        found = None
        for display in self.hass.data.get(DOMAIN, {}).values():
            if secrets.compare_digest(display.token.encode(), token.encode()):
                found = display
        return found

    async def get(self, request: web.Request, token: str, filename: str) -> web.Response:
        display = self._find(token)
        if display is None or filename not in FILENAMES:
            return web.Response(status=404)
        if display.options.get(CONF_LOCAL_ONLY, True) and not request_is_local(self.hass, request):
            return web.Response(status=404)
        headers = {"Cache-Control": "no-cache"}
        if display.picture is None:   # nothing drawn yet: the X4 keeps its last picture
            display.note_download(503, request.remote)
            return web.Response(status=503, headers={**headers, "Retry-After": "60"})
        etag = f'"{display.etag}"'
        headers["ETag"] = etag
        wanted = request.headers.get("If-None-Match")
        if wanted and (wanted.strip() == "*" or etag in [t.strip() for t in wanted.split(",")]):
            display.note_download(304, request.remote)
            return web.Response(status=304, headers=headers)
        display.note_download(200, request.remote)
        return web.Response(body=display.picture, content_type=display.content_type, headers=headers)
