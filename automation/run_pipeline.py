"""Launch or monitor a Fabric pipeline through the authenticated Fabric CLI.
Requires Python 3.9+ and an authenticated `fab` executable on PATH.
No credentials are stored by this script.
"""
import argparse
import json
import logging
import shutil
import subprocess
import time
from pathlib import Path
from uuid import UUID

WORKSPACE = 'Retail Data Platform.Workspace'
PIPELINE = WORKSPACE + '/PL_Retail_EndToEnd.DataPipeline'


def guid(value):
    return str(UUID(value.strip()))


def cli(*args):
    result = subprocess.run([shutil.which('fab') or 'fab', *args],
                            capture_output=True, text=True, encoding='utf-8',
                            errors='replace', timeout=120)
    if result.returncode:
        raise RuntimeError(f'Fabric CLI exit {result.returncode}: {result.stderr.strip() or result.stdout.strip()}')
    return result.stdout.strip()


def resource_id(path):
    return guid(cli('get', path, '-q', 'id').strip('"'))


def api(path, method):
    response = json.loads(cli('api', path, '-X', method, '--show_headers'))
    return int(response['status_code']), {k.lower(): v for k, v in response.get('headers', {}).items()}, response.get('text')


def interval(headers):
    try:
        return max(1, int(headers.get('retry-after', 60)))
    except (ValueError, TypeError):
        return 60


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--start', action='store_true', help='Start a new pipeline run')
    mode.add_argument('--run-id', type=guid, help='Monitor an existing run without starting another')
    parser.add_argument('--workspace-id', type=guid)
    parser.add_argument('--pipeline-id', type=guid)
    parser.add_argument('--timeout-minutes', type=int, default=30)
    args = parser.parse_args()
    if args.timeout_minutes <= 0:
        parser.error('--timeout-minutes must be positive')
    Path('logs').mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)s | %(message)s',
                        handlers=[logging.StreamHandler(), logging.FileHandler('logs/pipeline_runs.log', encoding='utf-8')])
    try:
        workspace = args.workspace_id or resource_id(WORKSPACE)
        pipeline = args.pipeline_id or resource_id(PIPELINE)
        base = f'workspaces/{workspace}/items/{pipeline}/jobs/instances'
        deadline = time.monotonic() + args.timeout_minutes * 60
        run_id = args.run_id
        delay = 0
        if args.start:
            # Never automatically retry a POST: it could launch a duplicate job.
            code, headers, body = api(f'workspaces/{workspace}/dataPipelines/{pipeline}/jobs/execute/instances', 'post')
            if code != 202:
                raise RuntimeError(f'Launch rejected (HTTP {code}): {body}')
            location = headers.get('location')
            run_id = guid(location.rstrip('/').split('/')[-1]) if location else guid(headers['x-ms-job-id'])
            logging.info('Launch accepted | run_id=%s', run_id)
            delay = interval(headers)
        logging.info('Monitoring run %s', run_id)
        while time.monotonic() < deadline:
            if delay:
                time.sleep(min(delay, max(0, deadline - time.monotonic())))
            if time.monotonic() >= deadline:
                break
            code, headers, body = api(f'{base}/{run_id}', 'get')
            if code in (429, 502, 503, 504):
                logging.warning('Temporary monitoring error HTTP %s', code)
                delay = interval(headers)
                continue
            if code != 200 or not isinstance(body, dict):
                raise RuntimeError(f'Monitoring request failed (HTTP {code}): {body}')
            status = body['status']
            logging.info('Status: %s', status)
            if status == 'Completed':
                logging.info('SUCCESS | start=%s | end=%s', body.get('startTimeUtc'), body.get('endTimeUtc'))
                return 0
            if status in ('Failed', 'Cancelled', 'Deduped'):
                logging.error('Run ended: %s | %s', status, body.get('failureReason'))
                return 1
            delay = interval(headers)
        logging.error('Monitoring timed out; the remote run was not cancelled. Run ID: %s', run_id)
        return 2
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as exc:
        logging.error('%s', exc)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
