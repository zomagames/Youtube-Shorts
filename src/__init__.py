

# Wikimedia/other free APIs answer 429 to busy shared GitHub runner IPs: retry politely with backoff on every requests.get.
import time as _time

import requests as _requests

_orig_get = _requests.get


def _polite_get(url, **kw):
    r = _orig_get(url, **kw)
    for n in range(4):
        if r.status_code != 429:
            break
        _time.sleep(5 * (n + 1))
        r = _orig_get(url, **kw)
    return r


_requests.get = _polite_get
