"""Capture/check the configured session; optional explicit navigation or click."""
import sys
import os
import json
from urllib.parse import urlsplit
from pathlib import Path
from agentarts_browser_smoke import load_settings
from agentarts_browser_capture import main as capture

if __name__=='__main__':
    settings=load_settings(Path.cwd()/'.env.agentarts')
    session=settings.get('AGENTARTS_BROWSER_SESSION_ID')
    if not session:
        print('cloud_session_configured=false')
        raise SystemExit(1)
    status_only='--status' in sys.argv
    page_only='--page' in sys.argv
    navigate='--navigate' in sys.argv
    click=None
    if '--click' in sys.argv:
        index=sys.argv.index('--click');click=(int(sys.argv[index+1]),int(sys.argv[index+2]))
    sys.argv=[sys.argv[0],session]
    try:
        if status_only or page_only or navigate or click:
            os.environ['AGENTARTS_BROWSER_DATA_ENDPOINT']=settings['AGENTARTS_BROWSER_DATA_ENDPOINT']
            from agentarts.sdk.tools import Browser
            browser=Browser(region=settings['AGENTARTS_REGION'],auth_type='API_KEY',verify_ssl=False)
            browser.browser_name=settings['AGENTARTS_BROWSER_NAME'];browser.session_id=session
            if click:
                result=browser.mouse_click(*click,api_key=settings['HUAWEICLOUD_SDK_BROWSER_API_KEY'])
            elif navigate:
                result=browser.navigate(url=settings['SENSE2ACT_PUBLIC_BASE_URL'].rstrip('/')+'/__gate/login',api_key=settings['HUAWEICLOUD_SDK_BROWSER_API_KEY'])
            elif page_only:result=browser.get_page_info(api_key=settings['HUAWEICLOUD_SDK_BROWSER_API_KEY'])
            else:result=browser.get_session(api_key=settings['HUAWEICLOUD_SDK_BROWSER_API_KEY'])
            safe={}
            def walk(value):
                if isinstance(value,dict):
                    for k,v in value.items():
                        if k in {'status','state','session_id','is_error','title','page_title'}:safe[k]=v
                        if k in {'current_url','url'} and isinstance(v,str):
                            u=urlsplit(v);safe['page_location']=u.scheme+'://'+u.netloc+u.path
                        if k=='text' and isinstance(v,str):
                            try:walk(json.loads(v))
                            except ValueError:pass
                        walk(v)
                elif isinstance(value,list):
                    for v in value:walk(v)
            walk(result)
            print(json.dumps(safe,ensure_ascii=True,default=str))
            print('session_response_fields='+','.join(result.keys()))
        else: capture()
    except BaseException as error:
        print('cloud_session_check_failed='+type(error).__name__)
        if hasattr(error,'status_code'): print('http_status='+str(error.status_code))
        raise SystemExit(1) from None
