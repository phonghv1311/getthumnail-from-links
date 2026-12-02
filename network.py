"""Bounded HTTPS responses with normal TLS verification and no redirects."""
import urllib.request

from settings import USER_AGENT


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get_bytes(url, *, limit=5 * 1024 * 1024, timeout=25):
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout) as response:
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError('Phản hồi vượt giới hạn bộ nhớ cho phép.')
    return payload
