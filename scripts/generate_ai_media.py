#!/usr/bin/env python3
"""Create AI-narrated MP3 and slide-based MP4 from approved written content."""
import argparse, asyncio, base64, datetime as dt, hashlib, json, os, re, shutil, subprocess, tempfile, textwrap, wave
from pathlib import Path
from urllib.parse import quote
from jsonschema import Draft202012Validator, FormatChecker
ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"
RATE = 24000

def read_json(p): return json.loads(Path(p).read_text(encoding="utf-8"))
def read_jsonl(p):
    p=Path(p)
    if not p.exists(): return []
    out=[]
    for n,line in enumerate(p.read_text(encoding="utf-8").splitlines(),1):
        if line.strip():
            try: out.append(json.loads(line))
            except json.JSONDecodeError as exc: raise RuntimeError(f"Malformed JSONL {p}:{n}") from exc
    return out
def atomic_write(p,b):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=p.name+".",dir=str(p.parent))
    try:
        with os.fdopen(fd,"wb") as f: f.write(b); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def write_jsonl(p,rows): atomic_write(p,b"".join(json.dumps(x,sort_keys=True).encode()+b"\n" for x in rows))
def digest(b): return hashlib.sha256(b).hexdigest()
def stable_id(*parts): return "media-"+digest("|".join(map(str,parts)).encode())[:32]
def validate(row,name):
    schema=read_json(SCHEMAS/name); Draft202012Validator.check_schema(schema)
    errors=list(Draft202012Validator(schema,format_checker=FormatChecker()).iter_errors(row))
    if errors: raise ValueError(f"{name}: {errors[0].message}")
def select_approved(state,config):
    root=Path(state)/"content"; assets=read_jsonl(root/"content_assets.jsonl"); approvals=read_jsonl(root/"content_approvals.jsonl")
    approved={(x.get("asset_id"),x.get("asset_revision"),tuple(sorted(x.get("evidence_ids",[])))) for x in approvals if x.get("state")=="approved"}
    selected=[]
    for asset in assets:
        key=(asset.get("asset_id"),asset.get("asset_revision"),tuple(sorted(asset.get("evidence_ids",[]))))
        if asset.get("content_type") in config["selection"]["content_types"] and asset.get("status")=="draft_requires_review" and key in approved: selected.append(asset)
    selected.sort(key=lambda x:(x.get("generated_at",""),x["asset_id"]))
    return selected[:max(0,int(config.get("max_assets_per_run",1)))]
def narration_text(markdown,disclosure,limit):
    lines=[]; refs=False; code=False
    for raw in markdown.splitlines():
        line=raw.strip()
        if line.startswith("```"): code=not code; continue
        if code: continue
        if re.match(r"^#{1,6}\s+Evidence references",line,re.I): refs=True
        if refs or not line or line.startswith(">"): continue
        line=re.sub(r"\[([^]]+)\]((https?://[^)]+))",r"\\1",line)
        line=re.sub(r"\[[CE]\d+\]","",line); line=re.sub(r"^#{1,6}\s+","",line)
        line=re.sub(r"^[-*]\s+","",line); line=re.sub(r"`([^`]+)`",r"\\1",line)
        line=re.sub(r"\*\*(.*?)\*\*",r"\\1",line); line=re.sub(r"https?://\S+","source link",line)
        line=re.sub(r"\s+"," ",line).strip()
        if line: lines.append(line)
    body=" ".join(lines); full=disclosure.strip()+" "+body
    if len(full)>int(limit): raise ValueError("Narration exceeds configured character limit")
    if len(body)<80: raise ValueError("Approved content too short for media")
    return full
def make_storyboard(title,text,maximum):
    sentences=[x.strip() for x in re.split(r"(?<=[.!?])\s+",text) if x.strip()]
    if not sentences: raise ValueError("No narration")
    count=min(max(2,int(maximum)),len(sentences)); target=max(1,sum(len(x.split()) for x in sentences)/count)
    groups=[[] for _ in range(count)]; index=0; words=0
    for sentence in sentences:
        if index<count-1 and words>=target and groups[index]: index+=1; words=0
        groups[index].append(sentence); words+=len(sentence.split())
    groups=[group for group in groups if group]
    slides=[]
    for n,group in enumerate(groups,1):
        body=" ".join(group).strip(); slides.append({"slide":n,"heading":title[:90] if n==1 else f"Engineering briefing | {n:02d}","narration":body,"word_count":len(body.split())})
    return {"schema_version":1,"title":title,"slides":slides,"voice_disclosure":"AI-generated voice"}
async def realtime_audio(text,api_key,model,voice,instructions):
    import websockets
    uri="wss://api.openai.com/v1/realtime?model="+quote(model,safe="-._"); chunks=[]
    async with websockets.connect(uri,additional_headers={"Authorization":"Bearer "+api_key},open_timeout=30,close_timeout=10,max_size=None) as ws:
        first=json.loads(await asyncio.wait_for(ws.recv(),timeout=30))
        if first.get("type")=="error": raise RuntimeError("Realtime session error")
        await ws.send(json.dumps({"type":"session.update","session":{"type":"realtime","output_modalities":["audio"],"instructions":instructions,"audio":{"output":{"format":{"type":"audio/pcm","rate":RATE},"voice":voice}}}}))
        ready=False
        while not ready:
            event=json.loads(await asyncio.wait_for(ws.recv(),timeout=60))
            if event.get("type")=="error": raise RuntimeError("Realtime configuration failed")
            ready=event.get("type")=="session.updated"
        await ws.send(json.dumps({"type":"conversation.item.create","item":{"type":"message","role":"user","content":[{"type":"input_text","text":"Read this script verbatim. Do not add or omit content:\\n\\n"+text}]}}))
        await ws.send(json.dumps({"type":"response.create","response":{"output_modalities":["audio"]}}))
        done=False
        while not done:
            event=json.loads(await asyncio.wait_for(ws.recv(),timeout=240)); kind=event.get("type")
            if kind=="error": raise RuntimeError("Realtime generation failed")
            if kind=="response.output_audio.delta": chunks.append(base64.b64decode(event.get("delta","")))
            if kind=="response.done":
                if event.get("response",{}).get("status")!="completed": raise RuntimeError("Realtime response incomplete")
                done=True
    audio=b"".join(chunks)
    if not audio: raise RuntimeError("Realtime returned no audio")
    return audio
def run(args):
    result=subprocess.run(args,capture_output=True,text=True)
    if result.returncode: raise RuntimeError("Command failed: "+result.stderr[-3000:])
def write_wav(path,pcm):
    if len(pcm)%2: raise ValueError("Invalid PCM16")
    with wave.open(str(path),"wb") as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(RATE); f.writeframes(pcm)
def duration(path):
    with wave.open(str(path),"rb") as f: return f.getnframes()/f.getframerate()
def vtt_text(text,seconds):
    parts=[x.strip() for x in re.split(r"(?<=[.!?])\s+",text) if x.strip()]; weights=[max(1,len(x)) for x in parts]; total=sum(weights); cursor=0.0
    def stamp(v):
        ms=int(v*1000); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000); return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"
    out=["WEBVTT","","NOTE Cue timing is estimated from text length; review alignment.",""]
    for i,part in enumerate(parts,1):
        end=seconds if i==len(parts) else cursor+seconds*weights[i-1]/total
        out.extend([str(i),stamp(cursor)+" --> "+stamp(end),textwrap.fill(part,78),""]); cursor=end
    return "\\n".join(out)
def render_video(board,wav,dest,config,tmp):
    ffmpeg=shutil.which("ffmpeg")
    if not ffmpeg: raise RuntimeError("FFmpeg required")
    video=config["video"]
    for key in ("font_file","font_bold_file"):
        if not Path(video[key]).exists(): raise RuntimeError("Missing font: "+video[key])
    def filter_path(value):
        return str(value).replace("\\", "/").replace(":", "\\:")
    total_duration=duration(wav); slides=board["slides"]; weights=[max(1,x["word_count"]) for x in slides]; total=sum(weights); clips=[]
    for i,slide in enumerate(slides):
        span=total_duration*weights[i]/total
        title=Path(tmp)/f"title-{i}.txt"; body=Path(tmp)/f"body-{i}.txt"; footer=Path(tmp)/f"footer-{i}.txt"
        title.write_text(textwrap.fill(slide["heading"],38),encoding="utf-8"); body.write_text(textwrap.fill(slide["narration"],54),encoding="utf-8")
        footer.write_text("AI-GENERATED VOICE | SOURCE-LINKED ENGINEERING BRIEFING",encoding="utf-8")
        clip=Path(tmp)/f"slide-{i}.mp4"
        filters=[f"drawbox=x=100:y=100:w=1720:h=880:color={video['panel']}@1:t=fill",f"drawbox=x=100:y=100:w=16:h=880:color={video['accent']}@1:t=fill",f"drawtext=fontfile={filter_path(video['font_bold_file'])}:textfile={filter_path(title)}:expansion=none:fontcolor=white:fontsize=58:x=170:y=190",f"drawtext=fontfile={filter_path(video['font_file'])}:textfile={filter_path(body)}:expansion=none:fontcolor=0xD7E1EE:fontsize=34:x=170:y=390",f"drawtext=fontfile={filter_path(video['font_file'])}:textfile={filter_path(footer)}:expansion=none:fontcolor={video['accent']}:fontsize=20:x=170:y=900"]
        run([ffmpeg,"-y","-f","lavfi","-i",f"color=c={video['background']}:s={video['width']}x{video['height']}:r={video['fps']}:d={span:.3f}","-vf",",".join(filters),"-an","-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p",str(clip)])
        clips.append(clip)
    concat=Path(tmp)/"concat.txt"; concat.write_text("".join("file '"+p.as_posix()+"'\\n" for p in clips),encoding="utf-8")
    run([ffmpeg,"-y","-f","concat","-safe","0","-i",str(concat),"-i",str(wav),"-c:v","copy","-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart",str(dest)])
def encode_mp3(wav_path, mp3_path):
    ffmpeg=shutil.which("ffmpeg")
    if not ffmpeg: raise RuntimeError("FFmpeg is required to encode MP3")
    run([ffmpeg,"-y","-i",str(wav_path),"-codec:a","libmp3lame","-qscale:a","3",str(mp3_path)])

def tts_ai_audio(text, model, voice, language, speed=1.0, api_key="", instructions=""):
    """Generate speech using the hosted TTS.ai free Piper API."""
    import time
    import urllib.error
    import urllib.parse
    import urllib.request

    def request(url, payload=None):
        headers = {"Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if api_key:
            headers["Authorization"] = "Bearer " + api_key
        req = urllib.request.Request(url, data=payload, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=180) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read(1000).decode("utf-8", errors="replace")
            if exc.code == 429:
                raise RuntimeError("TTS.ai free-tier rate limit reached. Wait before retrying.") from exc
            raise RuntimeError(f"TTS.ai request failed ({exc.code}): {detail}") from exc

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required to normalize hosted TTS audio")

    # Resolve a real provider voice ID instead of assuming a voice name.
    if voice in ("", "auto"):
        query = urllib.parse.urlencode({"model": model, "language": language})
        catalog = json.loads(request("https://api.tts.ai/v1/voices/?" + query).decode("utf-8"))
        voices = catalog if isinstance(catalog, list) else (
            catalog.get("voices") or catalog.get("results") or catalog.get("data") or []
        )
        if not voices:
            raise RuntimeError(f"TTS.ai has no listed voices for {model}/{language}")
        voice = voices[0].get("id") or voices[0].get("voice_id") or voices[0].get("name")
        if not voice:
            raise RuntimeError("TTS.ai voice catalog returned a voice without an ID")

    # Anonymous requests are capped at 500 characters; keep each request below that.
    pcm_parts = []
    for part in (text[i:i + 450] for i in range(0, len(text), 450)):
        payload = json.dumps({
            "text": part, "model": model, "voice": voice,
            "format": "mp3", "speed": float(speed), "language": language,
            "instructions": instructions[:500] if instructions else ""
        }).encode("utf-8")
        job = json.loads(request("https://api.tts.ai/v1/tts/", payload).decode("utf-8"))
        job_id = job.get("uuid")
        if not job_id:
            raise RuntimeError("TTS.ai response did not include a job UUID")
        audio_url = None
        for _ in range(90):
            poll_url = "https://api.tts.ai/v1/speech/results/?" + urllib.parse.urlencode({"uuid": job_id})
            result = json.loads(request(poll_url).decode("utf-8"))
            if result.get("status") == "completed":
                audio_url = result.get("result_url")
                break
            if result.get("status") == "failed":
                raise RuntimeError("TTS.ai generation failed: " + str(result.get("error", "unknown error")))
            time.sleep(1.5)
        if not audio_url:
            raise RuntimeError("Timed out waiting for TTS.ai audio job")
        parsed = urllib.parse.urlparse(audio_url)
        if parsed.scheme != "https" or parsed.hostname != "api.tts.ai":
            raise RuntimeError("TTS.ai returned an unexpected audio download host")
        audio = request(audio_url)
        converted = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
             "-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1", "-ar", str(RATE), "pipe:1"],
            input=audio, capture_output=True
        )
        if converted.returncode or not converted.stdout:
            raise RuntimeError("Could not decode TTS.ai audio result")
        pcm_parts.append(converted.stdout)
    if not pcm_parts:
        raise RuntimeError("TTS.ai returned no audio")
    return b"".join(pcm_parts)

def build(config_path,state_dir,output_dir,api_key="",generated_at=None,audio_fn=None,video_fn=None,mp3_fn=None):
    config=read_json(config_path)
    if config.get("schema_version")!=1: raise RuntimeError("Unsupported media config")
    policy=config.get("publishing",{})
    if policy.get("direct_publish") is not False or policy.get("social_scheduling") is not False: raise RuntimeError("Publishing forbidden")
    if policy.get("media_review_required") is not True: raise RuntimeError("Media review mandatory")
    provider=config.get("provider", "tts_ai")
    if provider not in ("tts_ai", "openai_realtime"):
        raise RuntimeError(f"Unsupported speech provider: {provider}")
    if provider == "openai_realtime" and not api_key:
        raise RuntimeError("OPENAI_API_KEY is required for openai_realtime")
    generated_at=generated_at or dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
    state=Path(state_dir); out=Path(output_dir); content=state/"content"; assets=select_approved(state,config)
    media=state/"media"; media.mkdir(parents=True,exist_ok=True); manifest_path=media/"media_manifest.jsonl"; approvals_path=media/"media_approvals.jsonl"
    old_manifest=read_jsonl(manifest_path); old_approvals=read_jsonl(approvals_path); old_by_source={x["source_content_asset_id"]:x for x in old_manifest}; approvals_by_id={x["media_id"]:x for x in old_approvals}
    out.mkdir(parents=True,exist_ok=True)
    if audio_fn is None:
        if provider == "tts_ai":
            audio_fn=lambda script,_key,_model,_voice,_instructions: tts_ai_audio(
                script, config["model"], config["voice"], config.get("language", "en"),
                config.get("speed", 1.0), os.environ.get("TTS_AI_API_KEY", ""), config.get("voice_instructions", "")
            )
        else:
            audio_fn=realtime_audio
    video_fn=video_fn or render_video; mp3_fn=mp3_fn or encode_mp3; generated=[]
    for asset in assets:
        body_path=content/asset["body_file"]
        if not body_path.exists(): raise FileNotFoundError("Approved content body missing")
        body=body_path.read_text(encoding="utf-8")
        if digest(body.encode())!=asset["body_sha256"]: raise ValueError("Content body hash does not match manifest")
        if not asset.get("evidence_ids"): raise ValueError("Approved content lacks evidence IDs")
        script=narration_text(body,config["voice_disclosure"],config["max_narration_characters"]); script_hash=digest(script.encode())
        media_id=stable_id(asset["asset_id"],asset["asset_revision"],script_hash,config["model"],config["voice"]); prior=old_by_source.get(asset["asset_id"])
        if prior and prior.get("source_content_revision")==asset["asset_revision"] and prior.get("narration_sha256")==script_hash and approvals_by_id.get(prior["media_id"],{}).get("state") in ("draft","in_review","approved"): generated.append(prior); continue
        board=make_storyboard(asset["title"],script,config["max_slides"]); directory=out/media_id; directory.mkdir(parents=True,exist_ok=True)
        transcript=script+"\\n\\nDisclosure: AI-generated voice.\\n"; atomic_write(directory/"transcript.txt",transcript.encode())
        atomic_write(directory/"storyboard.json",(json.dumps(board,indent=2)+"\\n").encode())
        audio_result=audio_fn(script,api_key,config["model"],config["voice"],config["voice_instructions"])
        pcm=asyncio.run(audio_result) if asyncio.iscoroutine(audio_result) else audio_result
        wav=directory/"narration.wav"; mp3=directory/"narration.mp3"; mp4=directory/"briefing.mp4"; vtt=directory/"subtitles.vtt"
        write_wav(wav,pcm); mp3_fn(wav,mp3)
        atomic_write(vtt,vtt_text(script,duration(wav)).encode())
        with tempfile.TemporaryDirectory(prefix="media-render-") as tmp: video_fn(board,wav,mp4,config,tmp)
        rel=lambda p:str(p.relative_to(out))
        record={"schema_version":1,"media_id":media_id,"source_content_asset_id":asset["asset_id"],"source_content_revision":asset["asset_revision"],"evidence_ids":sorted(asset["evidence_ids"]),"files":{"audio_mp3":rel(mp3),"video_mp4":rel(mp4),"transcript_txt":rel(directory/"transcript.txt"),"subtitles_vtt":rel(vtt),"storyboard_json":rel(directory/"storyboard.json")},"narration_sha256":script_hash,"audio_sha256":digest(mp3.read_bytes()),"video_sha256":digest(mp4.read_bytes()),"generated_at":generated_at,"provider":provider,"model":config["model"],"voice":config["voice"],"voice_disclosure":"AI-generated voice","review_state":"draft_requires_review"}
        validate(record,"media_asset.schema.json"); generated.append(record)
    manifest={x["media_id"]:x for x in old_manifest}; manifest.update({x["media_id"]:x for x in generated}); approval_map={x["media_id"]:x for x in old_approvals}
    for row in generated:
        if row["media_id"] not in approval_map:
            approval={"schema_version":1,"id":stable_id("approval",row["media_id"]),"media_id":row["media_id"],"source_content_asset_id":row["source_content_asset_id"],"source_content_revision":row["source_content_revision"],"evidence_ids":row["evidence_ids"],"state":"draft","created_at":generated_at,"updated_at":generated_at,"decision_notes":"AI-generated voice and video require human review."}
            validate(approval,"media_approval.schema.json"); approval_map[row["media_id"]]=approval
    write_jsonl(manifest_path,sorted(manifest.values(),key=lambda x:x["media_id"])); write_jsonl(approvals_path,sorted(approval_map.values(),key=lambda x:x["media_id"]))
    summary={"schema_version":1,"generated_at":generated_at,"approved_source_assets_found":len(assets),"media_assets_available":len(generated),"draft_only":True,"direct_publish":False,"social_scheduling":False,"voice_disclosure_included":True}
    atomic_write(media/"media_summary.json",(json.dumps(summary,indent=2)+"\\n").encode()); return generated,summary
def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--media-config",default="config/media.json"); parser.add_argument("--state-dir",default=os.environ.get("INGESTION_STATE_DIR","data/ingestion")); parser.add_argument("--output-dir",default=os.environ.get("MEDIA_OUTPUT_DIR","media-artifacts")); args=parser.parse_args()
    _,summary=build(args.media_config,args.state_dir,args.output_dir,os.environ.get("OPENAI_API_KEY","")); print(json.dumps(summary,indent=2,sort_keys=True))
if __name__=="__main__": main()