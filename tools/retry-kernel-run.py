#!/usr/bin/env python3
"""Re-run a macos-26 kernel job that GitHub never placed on a runner.

GitHub-hosted arm64 macOS runners run short of capacity, so a job can stay queued and be
cancelled about 15 minutes later with no runner and no steps (the run then shows
"The job was not acquired by Runner of type hosted even after multiple attempts"). A plain
re-run usually gets a runner.

Usage (token from GH_TOKEN, or the clipboard when GH_TOKEN is unset):
  python3 tools/retry-kernel-run.py --repo OWNER/NAME [--workflow kernel.yml] [--dry-run]
"""
import argparse
import json
import subprocess
import sys
import urllib.request

API = 'https://api.github.com'


def token():
    import os
    value = os.environ.get('GH_TOKEN')
    if value:
        return value.strip()
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-Command', '(Get-Clipboard -Raw).Trim()'],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:  # noqa: BLE001
        return ''


def call(path, tok, method='GET', body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method, headers={
        'Authorization': 'Bearer ' + tok,
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'unixnu-retry',
        'Content-Type': 'application/json',
    })
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def unplaced(job):
    """A job GitHub cancelled without ever giving it a runner."""
    return job.get('conclusion') == 'cancelled' and not job.get('runner_name') and not job.get('steps')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', required=True)
    ap.add_argument('--workflow', default='kernel.yml')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    tok = token()
    if not tok:
        sys.exit('no token: set GH_TOKEN or copy it to the clipboard')

    runs = call('/repos/%s/actions/workflows/%s/runs?per_page=10' % (args.repo, args.workflow), tok)['workflow_runs']
    for run in runs:
        jobs = call('/repos/%s/actions/runs/%s/jobs' % (args.repo, run['id']), tok)['jobs']
        bad = [j for j in jobs if unplaced(j)]
        state = '%s/%s' % (run['status'], run['conclusion'])
        print('run %s  %-22s  jobs=%d  unplaced=%d' % (run['id'], state, len(jobs), len(bad)))
        if run['status'] != 'completed' or run['conclusion'] != 'failure' or not bad:
            continue
        names = ', '.join(j['name'] for j in bad)
        print('  -> cancelled without a runner: %s' % names)
        if args.dry_run:
            print('  dry-run: would POST /repos/%s/actions/runs/%s/rerun-failed-jobs' % (args.repo, run['id']))
        else:
            call('/repos/%s/actions/runs/%s/rerun-failed-jobs' % (args.repo, run['id']), tok, 'POST')
            print('  requested re-run of the failed jobs')
        return 0
    print('nothing to retry')
    return 0


if __name__ == '__main__':
    sys.exit(main())
