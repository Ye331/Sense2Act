"""Dry-run by default. Remove one finished seed-analyst media calibration job."""
import argparse
import re
import subprocess
def main():
    parser=argparse.ArgumentParser();parser.add_argument('job_id');parser.add_argument('--apply',action='store_true');parser.add_argument('--confirm');args=parser.parse_args()
    if not re.fullmatch(r'mj_[A-Z0-9]{26}',args.job_id):parser.error('Invalid media job ID')
    if args.apply and args.confirm!=args.job_id:parser.error('Exact --confirm is required')
    target=f"SELECT j.id,j.state,j.result_id,j.title FROM media_review_jobs j JOIN users u ON u.id=j.owner_id WHERE j.id='{args.job_id}' AND u.email='analyst@sense2act.local'"
    sql='BEGIN TRANSACTION READ ONLY;\n'+target+';\nROLLBACK;'
    if args.apply:
        sql="BEGIN;\nCREATE TEMP TABLE media_reset_target ON COMMIT DROP AS "+target+";\n"+"""DO $guard$ BEGIN
IF NOT EXISTS(SELECT 1 FROM media_reset_target) OR EXISTS(SELECT 1 FROM media_reset_target WHERE state NOT IN ('completed','failed')) THEN
RAISE EXCEPTION 'Job missing, foreign-owned, or active'; END IF; END $guard$;
SELECT id,state,title FROM media_reset_target;
DELETE FROM media_review_jobs WHERE id IN (SELECT id FROM media_reset_target);
DELETE FROM media_reviews WHERE id IN (SELECT result_id FROM media_reset_target);
COMMIT;"""
    result=subprocess.run(['docker','compose','exec','-T','postgres','sh','-lc','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1'],input=sql,text=True,capture_output=True)
    if result.returncode:raise SystemExit('Reset refused: '+result.stderr[:400])
    print(result.stdout);print('reset_applied='+str(args.apply).lower())
if __name__=='__main__':main()
