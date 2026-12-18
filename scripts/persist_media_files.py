#!/usr/bin/env python3
"""Safely copy generated media into persistent state and bind paths to manifests."""
import argparse, hashlib, json, os, shutil, tempfile
from pathlib import Path, PurePosixPath

def readl(path):
    path=Path(path)
    if not path.exists(): return []
    rows=[]
    for n,line in enumerate(path.read_text(encoding="utf-8").splitlines(),1):
        if not line.strip(): continue
        row=json.loads(line)
        if not isinstance(row,dict): raise ValueError(f"Expected object at {path}:{n}")
        rows.append(row)
    return rows

def write_atomic(path,data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",dir=str(path.parent))
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def sync_media_files(state_dir, generated_dir):
    state=Path(state_dir).resolve(); generated=Path(generated_dir).resolve()
    manifest_path=state/"media"/"media_manifest.jsonl"
    rows=readl(manifest_path); updated=[]
    for row in rows:
        media_id=row.get("media_id","")
        if not media_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in media_id):
            raise ValueError("Unsafe media ID in manifest")
        files=row.get("files",{})
        if not isinstance(files,dict): raise ValueError("Invalid media file map")
        target_dir=state/"media"/"files"/media_id
        for field,relative in list(files.items()):
            if not isinstance(relative,str): raise ValueError("Invalid media path")
            rel=PurePosixPath(relative)
            if rel.is_absolute() or ".." in rel.parts: raise ValueError("Unsafe generated media path")
            candidate=generated.joinpath(*rel.parts)
            if any(part.is_symlink() for part in [candidate,*candidate.parents] if part != generated):
                raise ValueError(f"Symlink media path is forbidden: {relative}")
            source=candidate.resolve()
            if generated not in source.parents or not source.is_file():
                raise ValueError(f"Missing or unsafe media file: {relative}")
            name=source.name
            target=target_dir/name
            target.parent.mkdir(parents=True,exist_ok=True)
            temp=target.with_suffix(target.suffix+".tmp")
            shutil.copyfile(source,temp); os.replace(temp,target)
            files[field]="files/"+media_id+"/"+name
        updated.append(row)
    payload="".join(json.dumps(x,sort_keys=True)+"\n" for x in updated).encode()
    write_atomic(manifest_path,payload)
    return {"media_assets":len(updated),"files_persisted":sum(len(x.get("files",{})) for x in updated)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state-dir",required=True); p.add_argument("--generated-dir",required=True)
    a=p.parse_args(); print(json.dumps(sync_media_files(a.state_dir,a.generated_dir),indent=2))
if __name__=="__main__": main()
