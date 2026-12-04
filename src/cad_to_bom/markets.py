"""Marketplaces: where a part can be bought, the currency its prices are in, and how to search it."""
from urllib.parse import quote, quote_plus

AMAZON = {
    "amazon.com": "USD", "amazon.ca": "CAD", "amazon.co.uk": "GBP", "amazon.de": "EUR", "amazon.fr": "EUR",
    "amazon.it": "EUR", "amazon.es": "EUR", "amazon.nl": "EUR", "amazon.se": "SEK", "amazon.pl": "PLN",
    "amazon.co.jp": "JPY", "amazon.com.au": "AUD", "amazon.in": "INR", "amazon.com.mx": "MXN",
    "amazon.com.br": "BRL", "amazon.sg": "SGD", "amazon.ae": "AED",
}

OTHER = {
    "mcmaster": {"name": "McMaster-Carr", "currency": "USD", "badge": "M", "color": "#2e5b34",
                 "search": "https://www.mcmaster.com/{q_path}/"},
    "digikey": {"name": "DigiKey", "currency": "USD", "badge": "D", "color": "#cc0000",
                "search": "https://www.digikey.com/en/products/result?keywords={q}"},
    "mouser": {"name": "Mouser", "currency": "USD", "badge": "Mo", "color": "#0b5aa2",
               "search": "https://www.mouser.com/c/?q={q}"},
}


def builtin(mid):
    """The built-in marketplace `mid` ("amazon.ca", "aliexpress", ...), or None."""
    if mid in AMAZON:
        name = "Amazon" + mid[len("amazon"):]
        return {"id": mid, "name": name, "currency": AMAZON[mid], "badge": "a", "color": "#232f3e",
                "search": f"https://www.{mid}/s?k={{q}}"}
    if mid == "aliexpress":
        return {"id": mid, "name": "AliExpress", "currency": "USD", "badge": "A", "color": "#e62e04",
                "search": "https://www.aliexpress.com/wholesale?SearchText={q}"}
    if mid in OTHER:
        return dict(OTHER[mid], id=mid)
    return None


def resolve(spec):
    """A marketplace from the config: a built-in id, or a table {id, name, currency, search, ...} (which can also
    override a built-in's fields, e.g. {id = "aliexpress", currency = "CAD"} when your account shows CAD)."""
    if isinstance(spec, str):
        m = builtin(spec)
        if not m:
            raise ValueError(f"unknown marketplace {spec!r}; built-in: {', '.join([*AMAZON, 'aliexpress', *OTHER])}, "
                             "or give a table with id, name, currency and search")
        return {**m, "builtin": True}
    m = dict(builtin(spec["id"]) or {"badge": spec.get("name", spec["id"])[:1].upper(), "color": "#5b6470",
                                      "search": ""})
    m.update(spec)
    m.setdefault("name", m["id"])
    m["builtin"] = builtin(m["id"]) is not None
    if "currency" not in m:
        raise ValueError(f"marketplace {m['id']!r} needs a currency")
    return m


def search_url(market, query):
    """`{q}` is the query form-encoded (spaces as +), `{q_path}` percent-encoded for a URL path."""
    t = market.get("search") or ""
    return t.replace("{q_path}", quote(query, safe="")).replace("{q}", quote_plus(query)) if t else ""
