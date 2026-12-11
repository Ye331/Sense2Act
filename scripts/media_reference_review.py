"""Bounded local video/audio comparison; never a deepfake authenticity verdict.

Only explicitly supplied local files are decoded. Network protocols are disabled.
The reference's provenance must be established separately by the reviewer.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from PIL import Image, ImageChops, ImageStat


def command(args, timeout=60):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True, timeout=timeout).stdout


def fingerprint(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''): digest.update(chunk)
    return digest.hexdigest()


def probe(path, ffprobe):
    return json.loads(command([ffprobe,'-v','error','-max_alloc','67108864','-format_whitelist','mov,matroska,webm,avi','-protocol_whitelist','file,pipe',
        '-show_format','-show_streams','-of','json',str(path)]))


def thumbnail(image):
    output=io.BytesIO(); image.save(output,format='JPEG',quality=78,optimize=True)
    return 'data:image/jpeg;base64,'+base64.b64encode(output.getvalue()).decode('ascii')


def waveform(pcm, max_bins=300):
    """Bounded peak envelope from the actual mono 8kHz little-endian samples."""
    if pcm is None:
        return None
    import struct
    samples=[value[0] for value in struct.iter_unpack('<h',pcm)]
    if not samples:
        return {'duration_seconds':0,'sample_rate':8000,'bin_seconds':0,'peaks':[]}
    step=max(1,math.ceil(len(samples)/max_bins))
    peaks=[round(max(abs(value) for value in samples[start:start+step])/32768,5)
           for start in range(0,len(samples),step)]
    return {'duration_seconds':len(samples)/8000,'sample_rate':8000,'bin_seconds':step/8000,'peaks':peaks}


def decode(path, directory, ffmpeg, ffprobe):
    info=probe(path,ffprobe)
    duration=float(info.get('format',{}).get('duration',0))
    if not math.isfinite(duration) or duration<=0 or duration>30:
        raise ValueError('Use a local video clip between 0 and 30 seconds')
    if not any(s.get('codec_type')=='video' for s in info.get('streams',[])):
        raise ValueError('A decodable video track is required')
    command([ffmpeg,'-v','error','-nostdin','-max_alloc','67108864','-threads','2','-format_whitelist','mov,matroska,webm,avi','-protocol_whitelist','file,pipe','-i',str(path),
             '-t','30','-an','-vf','fps=2,scale=160:90:force_original_aspect_ratio=decrease,pad=160:90:(ow-iw)/2:(oh-ih)/2',
             '-frames:v','60',str(directory/'frame-%03d.png')])
    frames=[]
    for frame in sorted(directory.glob('frame-*.png')):
        with Image.open(frame) as image: frames.append(image.convert('RGB').copy())
    # Keep comparison at 160x90 for stable thresholds; store readable previews separately.
    video=next(s for s in info['streams'] if s.get('codec_type')=='video')
    preview_width=max(1,min(480,int(video.get('width') or 480)))
    preview_height=max(1,min(270,int(video.get('height') or 270)))
    command([ffmpeg,'-v','error','-nostdin','-max_alloc','67108864','-threads','2','-format_whitelist','mov,matroska,webm,avi','-protocol_whitelist','file,pipe','-i',str(path),
             '-t','30','-an','-vf',f'fps=2,scale={preview_width}:{preview_height}:force_original_aspect_ratio=decrease,pad={preview_width}:{preview_height}:(ow-iw)/2:(oh-ih)/2',
             '-frames:v','60',str(directory/'preview-%03d.jpg')])
    preview_frames=[]
    for frame in sorted(directory.glob('preview-*.jpg')):
        with Image.open(frame) as image: preview_frames.append(image.convert('RGB').copy())
    audio=None
    if any(s.get('codec_type')=='audio' for s in info.get('streams',[])):
        audio=command([ffmpeg,'-v','error','-nostdin','-max_alloc','67108864','-threads','2','-format_whitelist','mov,matroska,webm,avi','-protocol_whitelist','file,pipe','-i',str(path),
                       '-t','30','-vn','-ac','1','-ar','8000','-f','s16le','pipe:1'])
    return {'duration':duration,'frames':frames,'preview_frames':preview_frames,'preview_size':f'{preview_width}x{preview_height}','audio':audio,
            'metadata':{'duration_seconds':duration,'video_tracks':sum(s.get('codec_type')=='video' for s in info['streams']),
                        'audio_tracks':sum(s.get('codec_type')=='audio' for s in info['streams'])}}


def review(candidate: Path, reference: Path | None, ffmpeg=None, ffprobe=None):
    ffmpeg=ffmpeg or shutil.which('ffmpeg'); ffprobe=ffprobe or shutil.which('ffprobe')
    if not ffmpeg or not ffprobe: raise RuntimeError('Install ffmpeg and ffprobe first')
    for path in [candidate]+([reference] if reference else []):
        if not path.is_file() or path.stat().st_size>50*1024*1024:
            raise ValueError('A local file of at most 50 MiB is required')
    with tempfile.TemporaryDirectory(prefix='s2a-media-') as temp:
        root=Path(temp); (root/'candidate').mkdir(); (root/'reference').mkdir()
        actual=decode(candidate,root/'candidate',ffmpeg,ffprobe)
        baseline=decode(reference,root/'reference',ffmpeg,ffprobe) if reference else None
        changed=[]; previews=[]; audio_changed=[]
        if baseline:
            for i in range(max(len(actual['frames']),len(baseline['frames']))):
                a=actual['frames'][i] if i<len(actual['frames']) else None
                b=baseline['frames'][i] if i<len(baseline['frames']) else None
                delta=sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/(3*255) if a and b else 1
                if delta>0.04:
                    changed.append({'start_seconds':i/2,'end_seconds':min(i/2+0.5,max(actual['duration'],baseline['duration'])),
                                    'mean_pixel_difference':round(delta,4)})
            if actual['audio'] is not None and baseline['audio'] is not None:
                import array
                for offset in range(0,max(len(actual['audio']),len(baseline['audio'])),16000):
                    a=array.array('h',actual['audio'][offset:offset+16000]); b=array.array('h',baseline['audio'][offset:offset+16000])
                    delta=sum(abs(x-y) for x,y in zip(a,b))/(max(len(a),len(b),1)*65536) if len(a)==len(b) else 1
                    if delta>0.02: audio_changed.append({'start_seconds':offset/16000,'end_seconds':offset/16000+1})
        # Save each bounded half-second position so scrubbing can change the visible frame.
        count=max(len(actual['preview_frames']),len(baseline['preview_frames']) if baseline else 0)
        for i in range(count):
            a=actual['preview_frames'][i] if i<len(actual['preview_frames']) else None
            b=baseline['preview_frames'][i] if baseline and i<len(baseline['preview_frames']) else None
            previews.append({'seconds':i/2,'candidate':thumbnail(a) if a else None,'reference':thumbnail(b) if b else None})
        # The API bounds stored result JSON to 200 kB. Keep endpoints and reduce
        # preview density when a longer or more detailed clip exceeds its budget.
        def preview_bytes():
            return sum(len(item.get('candidate') or '')+len(item.get('reference') or '') for item in previews)
        while len(previews)>2 and preview_bytes()>175000:
            previews=[item for i,item in enumerate(previews) if i%2==0 or i==len(previews)-1]
        same=bool(reference and fingerprint(candidate)==fingerprint(reference))
        audio_missing=bool(baseline and (actual['audio'] is None)!=(baseline['audio'] is None))
        difference=bool(changed or audio_changed or audio_missing or (baseline and abs(actual['duration']-baseline['duration'])>0.1))
        # Sampling cannot certify an entire differently encoded file as equal.
        decision='reference_match' if same else 'difference_found' if difference else 'unknown'
        result={'schema_version':'reference_media_comparison.v1','checked_at':datetime.now(timezone.utc).isoformat(),
            'candidate_sha256':fingerprint(candidate),'reference_sha256':fingerprint(reference) if reference else None,
            'candidate_metadata':actual['metadata'],'reference_metadata':baseline['metadata'] if baseline else None,
            'decision':decision,'deepfake_detection':'not_checked','reference_provenance':'requires_review',
            'five_dimensions':{
                'content_authenticity':{'status':'not_checked','reason':'未运行换脸、合成声音或媒体来源鉴伪。'},
                'factual_accuracy':{'status':'inconclusive','reason':'文件比对不证明视频中事件或陈述为真。'},
                'context_consistency':{'status':'inconclusive','reason':'仅适用于所给文件与片段范围；原始语境与对齐需复核。'},
                'source_reliability':{'status':'not_checked','reason':'参考来源由提交者提供，尚未独立认证。'},
                'evidence_sufficiency':{'status':'supported' if same else 'refuted' if difference else 'inconclusive',
                    'reason':'仅针对两份文件一致性这一前提；采样无差异不构成整段一致证明。'}},
            'usage_policy':{'intended_use':'核对给定视频是否与参考一致','decision':'eligible' if same else 'condition_not_met' if difference else 'unknown',
                'action_types':['internal_reference_comparison'],'requires_authorization':True,'public_authenticity_claim_allowed':False},
            'frame_differences':changed,'audio_differences':audio_changed,'audio_track_presence_changed':audio_missing,
            'audio_waveforms':{'candidate':waveform(actual['audio']), 'reference':waveform(baseline['audio']) if baseline else None},
            'previews':previews,'sample_preview':None,
            'method':{'frame_interval_seconds':0.5,'frame_size':'160x90','preview_size':actual['preview_size'],'pixel_difference_threshold':0.04,
                      'audio_window_seconds':1,'audio_difference_threshold':0.02,
                      'tool':'FFmpeg + Pillow reference comparison','tool_version':command([ffmpeg,'-version']).decode('utf-8','replace').splitlines()[0]},
            'scope':{'candidate_sha256':fingerprint(candidate),'reference_sha256':fingerprint(reference) if reference else None,
                     'start_seconds':0,'end_seconds':actual['duration'],'time_basis':'提交的视频片段内相对时间'},
            'uncertainty':['参考文件原始来源未独立认证','未运行专业深伪检测','抽样可能遗漏短时差异','差异原因尚未裁定'],
            'usage_conditions':['仅比较给定参考文件；参考来源真实性需另行核实。','差异可能来自剪辑、转码或时间对齐，不等于恶意伪造。',
                                '抽帧可能遗漏短时修改；未发现差异不证明内容真实。','换脸、合成声音及事件真实性未检查，不可据此对外承诺。']}
        # Reserve room for the server's sample classification and JSON encoding.
        while len(result['previews'])>2 and len(json.dumps(result,ensure_ascii=False,separators=(',',':')))>190000:
            result['previews']=[item for i,item in enumerate(result['previews']) if i%2==0 or i==len(result['previews'])-1]
        return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate',type=Path); parser.add_argument('--reference',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--report-id'); parser.add_argument('--title',default='参考视频一致性核验')
    args=parser.parse_args()
    result=review(args.candidate.resolve(),args.reference.resolve() if args.reference else None)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('media_review_decision='+result['decision'])
    if args.report_id:
        from agentarts_execution_worker import local_settings,ROOT
        from demo import Api
        api=Api('http://127.0.0.1:8080',local_settings(ROOT/'.env')['INTERNAL_API_KEY'])
        saved=api.call('POST','/internal/media-reviews',{'report_id':args.report_id,'title':args.title,'result':result},internal=True)
        print('media_review_id='+saved['id'])


if __name__=='__main__': main()
