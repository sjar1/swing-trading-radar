"""Fail-closed pure review of security inventory, never a migration executor."""
REQUIRED=("tables_owned_by_privileged_roles","privileged_role_membership_edges",
          "intraday_tables_without_forced_rls","intraday_policy_count",
          "anon_accessible_tables","authenticated_accessible_tables",
          "service_role_accessible_tables")
def evaluate(inventory,backup_restore_verified=False,producer_identity_verified=False):
 blockers=[]
 if not isinstance(inventory,dict) or any(k not in inventory or type(inventory[k]) is not int or inventory[k]<0 for k in REQUIRED):
  return {"deployment_permitted":False,"blockers":["missing_or_invalid_inventory"]}
 for key in ("anon_accessible_tables","authenticated_accessible_tables","service_role_accessible_tables"):
  if inventory[key]:blockers.append(key)
 if inventory["tables_owned_by_privileged_roles"]:blockers.append("privileged_ownership_requires_review")
 if inventory["privileged_role_membership_edges"]:blockers.append("privileged_membership_requires_review")
 if inventory["intraday_tables_without_forced_rls"]:blockers.append("forced_rls_missing")
 if inventory["intraday_policy_count"]==0:blockers.append("account_policies_missing")
 if not backup_restore_verified:blockers.append("backup_restore_unverified")
 if not producer_identity_verified:blockers.append("producer_identity_unverified")
 # Deployment never authorized by this offline assessor, even if all inputs clear.
 blockers.append("separate_production_change_approval_required")
 return {"deployment_permitted":False,"blockers":blockers}
