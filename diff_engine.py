"""
Diff engine for versioning account memos and agent specs.
Produces changelogs showing what changed between v1 and v2.
"""

import json
from datetime import datetime, timezone
from copy import deepcopy


def compute_diff(v1_data, v2_data, path=""):
    """
    Recursively compute differences between two dictionaries.
    
    Returns:
        list of change records
    """
    changes = []
    
    all_keys = set(list(v1_data.keys()) + list(v2_data.keys()))
    
    skip_keys = {"created_at", "updated_at", "version", "source"}
    
    for key in sorted(all_keys):
        if key in skip_keys:
            continue
            
        current_path = f"{path}.{key}" if path else key
        v1_val = v1_data.get(key)
        v2_val = v2_data.get(key)
        
        if v1_val == v2_val:
            continue
        
        if key not in v1_data:
            changes.append({
                "field": current_path,
                "change_type": "added",
                "old_value": None,
                "new_value": v2_val,
                "reason": f"New field '{key}' added during onboarding"
            })
        elif key not in v2_data:
            changes.append({
                "field": current_path,
                "change_type": "removed",
                "old_value": v1_val,
                "new_value": None,
                "reason": f"Field '{key}' removed during onboarding update"
            })
        elif isinstance(v1_val, dict) and isinstance(v2_val, dict):
            # Recurse into nested dicts
            changes.extend(compute_diff(v1_val, v2_val, current_path))
        elif isinstance(v1_val, list) and isinstance(v2_val, list):
            if set(map(str, v1_val)) != set(map(str, v2_val)):
                added = [x for x in v2_val if x not in v1_val]
                removed = [x for x in v1_val if x not in v2_val]
                changes.append({
                    "field": current_path,
                    "change_type": "modified",
                    "old_value": v1_val,
                    "new_value": v2_val,
                    "items_added": added,
                    "items_removed": removed,
                    "reason": f"List '{key}' updated with onboarding data"
                })
        else:
            changes.append({
                "field": current_path,
                "change_type": "modified",
                "old_value": v1_val,
                "new_value": v2_val,
                "reason": f"Field '{key}' updated from onboarding data"
            })
    
    return changes


def generate_changelog(account_id, company_name, v1_memo, v2_memo, v1_spec, v2_spec):
    """
    Generate a comprehensive changelog.
    
    Returns:
        dict: changelog data
        str: markdown formatted changelog
    """
    memo_changes = compute_diff(v1_memo, v2_memo)
    spec_changes = compute_diff(v1_spec, v2_spec)
    
    changelog_data = {
        "account_id": account_id,
        "company_name": company_name,
        "from_version": "v1",
        "to_version": "v2",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "memo_changes": memo_changes,
        "spec_changes": spec_changes,
        "total_memo_changes": len(memo_changes),
        "total_spec_changes": len(spec_changes)
    }
    
    # Generate markdown
    md_lines = [
        f"# Changelog: {company_name} ({account_id})",
        f"",
        f"**Version**: v1 → v2",
        f"**Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"",
        f"---",
        f"",
        f"## Account Memo Changes ({len(memo_changes)} changes)",
        f""
    ]
    
    if memo_changes:
        for change in memo_changes:
            md_lines.append(f"### `{change['field']}`")
            md_lines.append(f"- **Type**: {change['change_type']}")
            if change.get('old_value') is not None:
                old_display = json.dumps(change['old_value'], indent=2) if isinstance(change['old_value'], (dict, list)) else str(change['old_value'])
                md_lines.append(f"- **Old**: {old_display}")
            if change.get('new_value') is not None:
                new_display = json.dumps(change['new_value'], indent=2) if isinstance(change['new_value'], (dict, list)) else str(change['new_value'])
                md_lines.append(f"- **New**: {new_display}")
            if change.get('items_added'):
                md_lines.append(f"- **Added**: {change['items_added']}")
            if change.get('items_removed'):
                md_lines.append(f"- **Removed**: {change['items_removed']}")
            md_lines.append(f"- **Reason**: {change['reason']}")
            md_lines.append("")
    else:
        md_lines.append("_No changes to account memo._")
        md_lines.append("")
    
    md_lines.extend([
        f"## Agent Spec Changes ({len(spec_changes)} changes)",
        f""
    ])
    
    if spec_changes:
        for change in spec_changes:
            md_lines.append(f"### `{change['field']}`")
            md_lines.append(f"- **Type**: {change['change_type']}")
            md_lines.append(f"- **Reason**: {change['reason']}")
            md_lines.append("")
    else:
        md_lines.append("_No changes to agent spec._")
        md_lines.append("")
    
    changelog_md = "\n".join(md_lines)
    
    return changelog_data, changelog_md


def merge_memos(v1_memo, onboarding_extract):
    """
    Merge onboarding data into v1 memo to create v2.
    Rules:
    - Onboarding data overrides v1 for non-empty fields
    - v1 fields are preserved if onboarding has no data for them
    - questions_or_unknowns is recalculated
    """
    v2 = deepcopy(v1_memo)
    
    for key, value in onboarding_extract.items():
        if key in ("account_id", "created_at"):
            continue  # Preserve original
        
        if key == "questions_or_unknowns":
            continue  # Will recalculate
        
        if isinstance(value, dict):
            if key in v2 and isinstance(v2[key], dict):
                for sub_key, sub_val in value.items():
                    if sub_val:  # Only override if onboarding has data
                        v2[key][sub_key] = sub_val
            elif value:  # Any non-empty sub-value
                v2[key] = value
        elif isinstance(value, list):
            if value:  # Only override if onboarding has data
                # Merge lists (union)
                existing = v2.get(key, [])
                if isinstance(existing, list):
                    merged = list(existing)
                    for item in value:
                        if item not in merged:
                            merged.append(item)
                    v2[key] = merged
                else:
                    v2[key] = value
        elif isinstance(value, str):
            if value.strip():  # Only override if non-empty
                v2[key] = value
        elif value is not None:
            v2[key] = value
    
    v2["version"] = "v2"
    v2["source"] = "onboarding"
    v2["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    return v2