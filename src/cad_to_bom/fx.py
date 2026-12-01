"""Exchange rates: fetched from the European Central Bank's reference rates (via the Frankfurter API, no key),
cached for 12 hours, with rates from the config as a fallback or override."""
import json
import time
import urllib.request

URL = "https://api.frankfurter.app/latest?from=USD"
MAX_AGE = 12 * 3600


def rates(cache_file, overrides=None, offline=False):
    """{"base": "USD", "rates": {"USD": 1, "CAD": 1.4, ...}, "date": ..., "source": ...}; rates are units per USD."""
    data = None
    try:
        with open(cache_file) as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    if not offline and (not data or time.time() - data.get("fetched", 0) > MAX_AGE):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "cad-to-bom"})
            with urllib.request.urlopen(req, timeout=6) as r:
                j = json.load(r)
            data = {"base": "USD", "rates": {"USD": 1.0, **j["rates"]}, "date": j.get("date"),
                    "source": "ECB via frankfurter.app", "fetched": time.time()}
            try:
                with open(cache_file, "w") as f:
                    json.dump(data, f)
            except OSError:
                pass
        except Exception:
            pass                                            # offline: use the cache, however old, or the config
    data = data or {"base": "USD", "rates": {"USD": 1.0}, "date": None, "source": "none"}
    if overrides:
        data = {**data, "rates": {**data["rates"], **{k.upper(): float(v) for k, v in overrides.items()}}}
        data["source"] += " + config"
    return data


def convert(amount, frm, to, fx):
    r = fx["rates"]
    if amount is None or frm not in r or to not in r:
        return None
    return amount / r[frm] * r[to]
