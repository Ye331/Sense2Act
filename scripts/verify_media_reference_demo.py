"""Generate clearly labelled calibration clips and verify real media processing."""
from pathlib import Path
import json
import shutil
from media_reference_review import command,review

def main():
    root=Path('.venv/media-demo');root.mkdir(parents=True,exist_ok=True)
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg: raise RuntimeError('ffmpeg missing')
    original=root/'reference.mp4';changed=root/'edited.mp4';audio=root/'audio-edited.mp4'
    command([ffmpeg,'-v','error','-y','-f','lavfi','-i','testsrc2=size=320x180:rate=20:duration=4',
             '-f','lavfi','-i','sine=frequency=440:duration=4','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(original)])
    command([ffmpeg,'-v','error','-y','-i',str(original),'-vf',"drawbox=x=40:y=20:w=200:h=120:color=red:t=fill:enable='between(t,1,2)'",'-c:v','libx264','-c:a','copy',str(changed)])
    command([ffmpeg,'-v','error','-y','-i',str(original),'-f','lavfi','-i','sine=frequency=880:duration=4','-map','0:v','-map','1:a','-c:v','copy','-c:a','aac','-shortest',str(audio)])
    for name,candidate,reference,expected in [('match',original,original,'reference_match'),('edited',changed,original,'difference_found'),('audio',audio,original,'difference_found'),('unknown',original,None,'unknown')]:
        result=review(candidate,reference)
        assert result['decision']==expected,(name,result['decision'])
        assert result['deepfake_detection']=='not_checked'
        if name=='edited': assert any(1<=entry['start_seconds']<=2 for entry in result['frame_differences'])
        if name=='audio': assert result['audio_differences']
        (root/f'{name}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(name+'='+expected)
    (root/'README.txt').write_text('本目录为 FFmpeg 自动生成的测试图案与正弦音轨，用于校准差异定位，不是真实事件或深伪检测数据集。',encoding='utf-8')
    print('media_calibration_checks=4 passed')
if __name__=='__main__':main()
