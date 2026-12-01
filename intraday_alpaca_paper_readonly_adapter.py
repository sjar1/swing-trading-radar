"""Read-only Alpaca PAPER snapshot adapter; injectable HTTP transport.

Never submits orders. All returned data is untrusted until independently reconciled.
"""
from urllib.parse import urlencode, urlparse

class SnapshotBlocked(ValueError): pass

def _validate_base(base):
    p=urlparse(base)
    if p.scheme!="https" or p.hostname!="paper-api.alpaca.markets" or p.username or p.password or p.query or p.fragment or p.port or p.path not in ("","/"):
        raise SnapshotBlocked("paper_endpoint_required")
    return "https://paper-api.alpaca.markets"

def fetch_paper_snapshot(get, *, base_url="https://paper-api.alpaca.markets", max_pages=20):
    """get(url) is an injected read-only HTTP GET returning decoded JSON.

    No credentials are stored, logged, or passed through this adapter.
    Caller must provide authenticated transport and enforce request timeouts.
    """
    base=_validate_base(base_url)
    if type(max_pages) is not int or not 1<=max_pages<=100: raise SnapshotBlocked("invalid_page_limit")
    positions=get(base+"/v2/positions")
    if not isinstance(positions,list): raise SnapshotBlocked("invalid_positions")
    activities=[]
    cursor=None
    seen=set()
    for _ in range(max_pages):
        params={"activity_types":"FILL","direction":"desc","page_size":"100"}
        if cursor: params["page_token"]=cursor
        page=get(base+"/v2/account/activities?"+urlencode(params))
        if not isinstance(page,list): raise SnapshotBlocked("invalid_activities")
        if len(page)>100: raise SnapshotBlocked("oversized_page")
        if not page: break
        for item in page:
            if not isinstance(item,dict) or not isinstance(item.get("id"),str) or not item["id"]:
                raise SnapshotBlocked("invalid_activity")
            if item["id"] in seen: raise SnapshotBlocked("duplicate_activity")
            seen.add(item["id"])
        activities.extend(page)
        next_cursor=page[-1]["id"]
        if next_cursor==cursor: raise SnapshotBlocked("nonadvancing_cursor")
        cursor=next_cursor
        if len(page)<100: break
    else:
        raise SnapshotBlocked("history_pagination_not_certified")
    return {"status":"READ_ONLY_BROKER_SNAPSHOT_UNCERTIFIED","positions":positions,
            "activities":activities,"account_lifetime_history_verified":False,
            "independent_reconciliation_verified":False,"entry_permitted":False,
            "execution_enabled":False,"broker_writes":0,"database_writes":0}
