"""One-time private entitlement check. Output excludes identities, plan and balances."""
import os
import json
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError


class Direct(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def check():
    base='https://api.fintel.io'
    client=build_opener(Direct())
    with client.open(base+'/openapi.json',timeout=10) as r:
        schema=json.load(r)
    path='/v1/billing/status'
    if schema['paths'][path]['get'].get('x-fintel-billable') is not False:
        return 'skipped_unverified_cost'
    key=os.getenv('FINTEL_API_KEY')
    if not key:
        return 'missing_key'
    req=Request(base+path,headers={'X-API-KEY':key,'Accept':'application/json'})
    with client.open(req,timeout=12) as r:
        result=json.load(r)
    def scoped(a):
        if isinstance(a,dict):
            return any(k in ('scopes','granted_scopes') and isinstance(v,list) and 'prices:rt' in v
                       or scoped(v) for k,v in a.items())
        return False
    return 'authenticated_prices_scope_listed' if scoped(result) else 'authenticated_scope_unconfirmed'


if __name__=='__main__':
    try:
        status=check()
    except HTTPError as exc:
        status='http_'+str(exc.code)
    except Exception:
        status='unavailable'
    print('Fintel free status check:',status)
