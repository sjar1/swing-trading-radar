"""Fail-closed classification of uncertain asset classes in PAPER inventory."""

KNOWN_CLASSES={"us_equity","us_option","crypto"}

def asset_class_diagnostic(positions, orders):
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        raise ValueError("Malformed PAPER inventory")
    unknown_positions=sum(p.get("asset_class") not in KNOWN_CLASSES for p in positions)
    unknown_orders=sum(o.get("asset_class") not in KNOWN_CLASSES for o in orders)
    crypto_positions=sum(p.get("asset_class")=="crypto" for p in positions)
    crypto_orders=sum(o.get("asset_class")=="crypto" for o in orders)
    return {"unclassified_asset_positions_count":unknown_positions,
            "unclassified_asset_orders_count":unknown_orders,
            "non_equity_crypto_positions_count":crypto_positions,
            "non_equity_crypto_orders_count":crypto_orders,
            "all_inventory_asset_classes_recognized":unknown_positions==0 and unknown_orders==0,
            "asset_class_options_risk_verified":False,
            "execution_ready":False}
