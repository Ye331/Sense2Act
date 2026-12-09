"""Capture an eight-second analytic excerpt from the official downloadable video.
The derived clip is private local material, not a forensic authenticity proof.
"""
import hashlib
import json
import re
import shutil
import subprocess
import urllib.request
from urllib.parse import urlsplit
from pathlib import Path
from datetime import datetime, timezone

PAGE='https://developer.apple.com/videos/play/wwdc2025/286/'
def main():
    html=urllib.request.urlopen(PAGE,timeout=30).read().decode('utf-8')
    links=re.findall(r'href="(https://devstreaming-cdn\.apple\.com/[^"<>]+\.mp4[^"<>]*)"',html)
    source=next((link for link in links if '_sd.' in link.lower()),links[-1] if links else None)
    if not source or urlsplit(source).hostname!='devstreaming-cdn.apple.com': raise RuntimeError('Official video download not found')
    root=Path('.venv/media-demo');root.mkdir(parents=True,exist_ok=True);target=root/'apple-61-69.mp4'
    subprocess.run([shutil.which('ffmpeg') or 'ffmpeg','-v','error','-nostdin','-y','-ss','61','-i',source,'-t','8',
                    '-vf','scale=320:-2','-c:v','libx264','-preset','fast','-c:a','aac','-movflags','+faststart',str(target)],check=True,timeout=180,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    record={'source_page':PAGE,'source_download':source,'retrieved_at':datetime.now(timezone.utc).isoformat(),
            'original_start_seconds':61,'original_end_seconds':69,'transformation':'截取并转码为 320 像素宽分析副本',
            'derived_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'content_authenticity':'not_checked'}
    (root/'apple-provenance.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print('official_video_excerpt_saved=true bytes='+str(target.stat().st_size))
if __name__=='__main__':main()
