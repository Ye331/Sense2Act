"""Replace only a confirmed missing demo session; keep credentials local."""
import os
import re
import uuid
import sys
import base64
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from agentarts_browser_smoke import load_settings


def main():
    path=Path('.env.agentarts');settings=load_settings(path)
    root=settings['SENSE2ACT_PUBLIC_BASE_URL'].rstrip('/')
    if urlsplit(root).scheme!='https':raise ValueError('HTTPS preview required')
    os.environ['AGENTARTS_BROWSER_DATA_ENDPOINT']=settings['AGENTARTS_BROWSER_DATA_ENDPOINT']
    from agentarts.sdk.tools import Browser
    from agentarts.sdk.service.tools_http import ToolsAPIError
    key=settings['HUAWEICLOUD_SDK_BROWSER_API_KEY']
    browser=Browser(region=settings['AGENTARTS_REGION'],auth_type='API_KEY',verify_ssl=False)
    browser.browser_name=settings['AGENTARTS_BROWSER_NAME']
    browser.session_id=settings.get('AGENTARTS_BROWSER_SESSION_ID')
    if browser.session_id:
        try:
            browser.get_session(api_key=key)
        except ToolsAPIError as error:
            if error.status_code!=404:raise
        else:
            if '--replace-blank-demo' not in sys.argv:
                raise RuntimeError('Existing session is available; renewal refused')
            metadata=browser.get_session(api_key=key)
            if not metadata.get('name','').startswith('sense2act-g4-'):
                raise RuntimeError('Only this verification session can be replaced')
            from PIL import Image,ImageStat
            shot=browser.screenshot(format='jpeg',quality=45,api_key=key)['result']
            block=next(b for b in shot['content'] if b.get('type')=='image')
            stats=ImageStat.Stat(Image.open(BytesIO(base64.b64decode(block['data']))).convert('RGB'))
            if min(stats.mean)<250 or max(stats.stddev)>1:
                raise RuntimeError('Session page is not blank; replacement refused')
            browser.stop_session(api_key=key)
    name='sense2act-g4-'+uuid.uuid4().hex[:12]
    metadata=browser.start_session(browser_name=settings['AGENTARTS_BROWSER_NAME'],session_name=name,
        session_timeout=3600,viewport={'width':1280,'height':720},api_key=key)
    session=metadata['session_id']
    content=path.read_text(encoding='utf-8-sig')
    setting='AGENTARTS_BROWSER_SESSION_ID='+session
    if re.search(r'^AGENTARTS_BROWSER_SESSION_ID=.*$',content,re.M):
        content=re.sub(r'^AGENTARTS_BROWSER_SESSION_ID=.*$',setting,content,flags=re.M)
    else:content=content.rstrip()+'\n'+setting+'\n'
    path.write_text(content,encoding='utf-8')
    browser.navigate(url=root,api_key=key)
    print('session_name='+name,flush=True)
    print('session_id='+session,flush=True)
    print('session_config_updated=true',flush=True)


if __name__=='__main__':
    try:main()
    except BaseException as error:
        print('session_renewal_failed='+type(error).__name__)
        raise SystemExit(1) from None
