"""Explicitly read-only Alpaca PAPER REST adapter.

No POST/PATCH/PUT/DELETE transport exists in this module. Caller supplies a
transport for isolated testing; live use requires separately provisioned secrets
and an explicitly reviewed read-only workflow.
"""
import json
from urllib.parse import urlencode, urlsplit

PAPER_HOST = "paper-api.alpaca.markets"
ALLOWED_PATHS = frozenset({
    "/v2/account", "/v2/orders", "/v2/orders:by_client_order_id", "/v2/positions", "/v2/account/activities",
})


class PaperReadOnlyBlocked(ValueError):
    pass


def build_paper_get(path, params=None):
    if path not in ALLOWED_PATHS:
        raise PaperReadOnlyBlocked("endpoint_not_allowlisted")
    if params is not None and not isinstance(params, dict):
        raise PaperReadOnlyBlocked("invalid_query")
    query = {}
    for key, value in (params or {}).items():
        if not isinstance(key, str) or not key or not isinstance(value, (str, int, bool)):
            raise PaperReadOnlyBlocked("invalid_query")
        if key in {"url", "host", "method", "redirect"}:
            raise PaperReadOnlyBlocked("unsafe_query_key")
        query[key] = str(value).lower() if isinstance(value, bool) else str(value)
    suffix = "?" + urlencode(query) if query else ""
    return "https://" + PAPER_HOST + path + suffix


def fetch_paper_evidence(path, params=None, transport=None):
    if transport is None:
        raise PaperReadOnlyBlocked("transport_not_configured")
    url = build_paper_get(path, params)
    response = transport("GET", url)
    if not isinstance(response, (dict, list)):
        raise PaperReadOnlyBlocked("invalid_response")
    return response


def fetch_all_paper_orders(transport, max_pages=10, page_size=100):
    if type(max_pages) is not int or not 1 <= max_pages <= 100:
        raise PaperReadOnlyBlocked("invalid_page_limit")
    if type(page_size) is not int or not 1 <= page_size <= 500:
        raise PaperReadOnlyBlocked("invalid_page_size")
    all_orders = []
    seen_tokens = set()
    seen_ids = set()
    after = None
    for _ in range(max_pages):
        params = {"status": "all", "limit": page_size, "direction": "asc", "nested": "true"}
        if after is not None:
            params["after"] = after
        page = fetch_paper_evidence("/v2/orders", params, transport)
        if not isinstance(page, list):
            raise PaperReadOnlyBlocked("invalid_orders_page")
        if len(page) > page_size:
            raise PaperReadOnlyBlocked("oversized_page")
        if not page:
            return {"orders": all_orders, "complete": True, "execution_enabled": False}
        for order in page:
            if not isinstance(order, dict) or not isinstance(order.get("id"), str) or not order["id"]:
                raise PaperReadOnlyBlocked("invalid_order")
            if order["id"] in seen_ids:
                raise PaperReadOnlyBlocked("duplicate_order_across_pages")
            seen_ids.add(order["id"])
        all_orders.extend(page)
        if len(page) < page_size:
            return {"orders": all_orders, "complete": True, "execution_enabled": False}
        token = page[-1].get("submitted_at")
        # Timestamp-only pagination cannot prove completeness when multiple
        # orders share the boundary timestamp: the next page may skip ties.
        # Refuse to certify a full page in that case.
        if len(page) >= 2 and page[-2].get("submitted_at") == token:
            raise PaperReadOnlyBlocked("ambiguous_timestamp_page_boundary")
        if not isinstance(token, str) or not token or token in seen_tokens:
            raise PaperReadOnlyBlocked("pagination_not_progressing")
        seen_tokens.add(token)
        after = token
    return {"orders": all_orders, "complete": False, "execution_enabled": False}
