"""Local media processor. No cloud account or external detection service required."""
import argparse
import base64
import subprocess
import tempfile
import time
import threading
from pathlib import Path
from agentarts_execution_worker import Api, ROOT, local_settings, session_lock
from media_reference_review import review


def tick(api):
    jobs=api.call('POST','/internal/media-jobs/claim',{},internal=True)
    if not jobs: return False
    job=jobs[0]
    with tempfile.TemporaryDirectory(prefix='s2a-media-job-') as temp:
        directory=Path(temp)
        try:
            candidate=directory/'candidate.video'; candidate.write_bytes(base64.b64decode(job['candidate'],validate=True))
            reference=None
            if job.get('reference'):
                reference=directory/'reference.video'; reference.write_bytes(base64.b64decode(job['reference'],validate=True))
            result=review(candidate,reference)
        except Exception as exc:
            if isinstance(exc,ValueError) and '30 seconds' in str(exc): error='duration_invalid'
            elif isinstance(exc,ValueError) and 'video track' in str(exc): error='video_track_missing'
            elif isinstance(exc,subprocess.TimeoutExpired): error='process_timeout'
            elif isinstance(exc,subprocess.CalledProcessError): error='decode_failed'
            elif isinstance(exc,RuntimeError) and 'ffmpeg' in str(exc).lower(): error='processor_unavailable'
            else: error='processing_failed'
            api.call('POST',f"/internal/media-jobs/{job['id']}/finish",{'error':error},internal=True)
            print('media_job_failed='+job['id'],flush=True); return True
        api.call('POST',f"/internal/media-jobs/{job['id']}/finish",{'result':result},internal=True)
        print('media_job_completed='+job['id']+' decision='+result['decision'],flush=True)
    return True


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--once',action='store_true'); args=parser.parse_args()
    api=Api('http://127.0.0.1:8080',local_settings(ROOT/'.env')['INTERNAL_API_KEY'])
    with session_lock('local-media-review',ROOT/'.venv'):
        print('media_worker_ready=true',flush=True)
        stop=threading.Event()
        def heartbeat():
            while not stop.is_set():
                try: api.call('POST','/internal/media-worker/heartbeat',{},internal=True)
                except Exception: pass
                stop.wait(10)
        thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
        try:
            while True:
                try: tick(api)
                except Exception as exc:
                    print('media_worker_request_failed='+type(exc).__name__,flush=True)
                    if args.once: raise
                    time.sleep(10)
                if args.once: break
                time.sleep(3)
        finally: stop.set()


if __name__=='__main__': main()
