#!/usr/bin/env python3
"""Compute effective media review state against current content and evidence."""
import argparse, hashlib, json
from pathlib import Path

def readl(path):
    path=Path(path)
    if not path.exists(): return []
    rows=[]
    for n,line in enumerate(path.read_text(encoding="utf-8").splitlines(),1):
        if line.strip():
            row=json.loads(line)
            if not isinstance(row,dict): raise ValueError(f"Expected object at {path}:{n}")
            rows.append(row)
    return rows

def audit_media(state_dir):
    root=Path(state_dir); content=root/"content"; media=root/"media"
    content_assets=readl(content/"content_assets.jsonl")
    media_assets=readl(media/"media_manifest.jsonl")
    approvals=readl(media/"media_approvals.jsonl")
    content_by_id={}
    for row in content_assets:
        aid=row.get("asset_id")
        if aid in content_by_id: raise ValueError(f"Duplicate content asset ID: {aid}")
        content_by_id[aid]=row
    approval_by_id={}
    for row in approvals:
        mid=row.get("media_id")
        if mid in approval_by_id: raise ValueError(f"Duplicate media approval: {mid}")
        approval_by_id[mid]=row
    result=[]
    for item in media_assets:
        mid=item.get("media_id"); source_id=item.get("source_content_asset_id")
        current=content_by_id.get(source_id); approval=approval_by_id.get(mid,{})
        reasons=[]
        if current is None: reasons.append("source_content_missing")
        else:
            if current.get("asset_revision")!=item.get("source_content_revision"):
                reasons.append("source_content_revision_changed")
            if sorted(current.get("evidence_ids",[]))!=sorted(item.get("evidence_ids",[])):
                reasons.append("source_evidence_set_changed")
        state_value=approval.get("state","draft")
        if reasons and state_value=="approved": effective="stale"
        elif reasons: effective="blocked"
        else: effective=state_value
        result.append({"media_id":mid,"source_content_asset_id":source_id,
            "source_content_revision":item.get("source_content_revision"),
            "approval_state":state_value,"effective_review_state":effective,
            "stale_reasons":reasons,"evidence_ids":sorted(item.get("evidence_ids",[]))})
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--state-dir",required=True)
    a=p.parse_args(); print(json.dumps(audit_media(a.state_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()
