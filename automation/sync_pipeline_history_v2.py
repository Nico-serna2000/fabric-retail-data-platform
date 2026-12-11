"""Collect Fabric pipeline run history and prepare an idempotent Warehouse upsert.

Default: read only from Fabric, write a private SQL file locally.
Optional: --apply --server <warehouse SQL host> --user <Entra account>
requires azure-identity, pyodbc and Microsoft ODBC Driver 18 for SQL Server.
Uses browser-based Entra authentication and a SQL access token; no passwords stored.
Run one instance at a time; the audit table has no enforced unique constraint.
"""
import argparse
import json
import shutil
import struct
import subprocess
import uuid
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse, urlencode

WORKSPACE = 'Retail Data Platform.Workspace'
PIPELINE = 'PL_Retail_EndToEnd'
DATABASE = 'WH_Gold'
COLUMNS = ('run_id','pipeline_name','status','invoke_type','start_time_utc',
           'end_time_utc','duration_seconds','error_code','error_message','collected_at')


def fab(*args):
    exe = shutil.which('fab')
    if not exe:
        raise RuntimeError('Fabric CLI not found in PATH. Open your usual PowerShell.')
    p = subprocess.run([exe, *args], capture_output=True, encoding='utf-8',
                       errors='replace', timeout=120)
    if p.returncode:
        raise RuntimeError('Fabric CLI failed: ' + p.stderr.strip())
    return p.stdout.lstrip('\ufeff').strip()


def item_id(path):
    raw = fab('get', path, '-q', 'id').strip('"')
    return str(uuid.UUID(raw))


def fetch_runs(workspace, pipeline):
    base = f'workspaces/{workspace}/items/{pipeline}/jobs/instances'
    path, seen, out = base, set(), {}
    while path:
        if path in seen:
            raise RuntimeError('Repeated continuation page; aborting rather than importing a partial history.')
        seen.add(path)
        result = json.loads(fab('api', path, '-X', 'get'))
        if result.get('status_code') != 200:
            raise RuntimeError(f"API request failed: HTTP {result.get('status_code')}")
        data = result['text']
        for run in data['value']:
            if str(uuid.UUID(run['itemId'])) != pipeline:
                raise RuntimeError('Unexpected pipeline ID in API response.')
            out[str(uuid.UUID(run['id']))] = run
        token, uri = data.get('continuationToken'), data.get('continuationUri')
        if token:
            path = base + '?' + urlencode({'continuationToken': token})
        elif uri:
            u = urlparse(uri)
            if u.scheme != 'https' or u.netloc != 'api.fabric.microsoft.com' or u.path != '/v1/' + base:
                raise RuntimeError('Unexpected continuation URL.')
            path = base + ('?' + u.query if u.query else '')
        else:
            path = None
    return list(out.values())


def utc(value):
    if not value:
        return None
    d = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if d.tzinfo is None:
        # These fields are explicitly startTimeUtc/endTimeUtc in the API.
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).replace(tzinfo=None)


def fit(value, size):
    if value is None:
        return None
    # Fabric VARCHAR lengths are bytes under UTF-8 collations.
    return str(value).replace('\x00', '').encode('utf-8')[:size].decode('utf-8', 'ignore')


def normalize(runs):
    collected = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = []
    for r in runs:
        start, end = utc(r.get('startTimeUtc')), utc(r.get('endTimeUtc'))
        duration = None
        if start is not None and end is not None:
            if end < start:
                raise ValueError('Run end precedes start')
            duration = Decimal(str((end-start).total_seconds())).quantize(Decimal('0.001'))
        err = r.get('failureReason') or {}
        rows.append((str(uuid.UUID(r['id'])), PIPELINE, fit(r['status'],30),
                     fit(r.get('invokeType'),30), start, end, duration,
                     fit(err.get('errorCode'),100), fit(err.get('message'),8000), collected))
    return rows


def literal(value):
    if value is None:
        return 'NULL'
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return "CAST('" + value.isoformat(timespec='microseconds') + "' AS DATETIME2(6))"
    return "'" + str(value).replace("'", "''") + "'"


def statements(row, param=False):
    # Sequential upsert; no DELETE, no change to runs absent from the API.
    cols = ', '.join(COLUMNS)
    assigns = ', '.join(c + ' = ' + ('?' if param else literal(v)) for c,v in zip(COLUMNS[1:], row[1:]))
    rid = '?' if param else literal(row[0])
    vals = ', '.join('?' if param else literal(v) for v in row)
    update = f'UPDATE dbo.audit_pipeline_runs SET {assigns} WHERE run_id = {rid};'
    insert = f'INSERT INTO dbo.audit_pipeline_runs ({cols}) SELECT {vals} WHERE NOT EXISTS (SELECT 1 FROM dbo.audit_pipeline_runs WHERE run_id = {rid});'
    return update, insert


def write_sql(rows, path):
    text = ['-- PRIVATE: operational history may contain IDs and error details.',
            '-- Run in WH_Gold. Do not execute two syncs concurrently.',
            'BEGIN TRY', 'BEGIN TRANSACTION;']
    for row in rows:
        text.extend(statements(row))
    text.extend(['COMMIT TRANSACTION;', 'END TRY', 'BEGIN CATCH',
                 'IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;', 'THROW;', 'END CATCH;',
                 'SELECT run_id, status, duration_seconds, error_code, start_time_utc FROM dbo.audit_pipeline_runs ORDER BY start_time_utc DESC;'])
    path.write_text('\n'.join(text)+'\n', encoding='utf-8')


def apply(rows, server, user, tenant=None):
    import pyodbc
    from azure.identity import InteractiveBrowserCredential
    if not server.endswith('.datawarehouse.fabric.microsoft.com') or not all(c.isalnum() or c in '.-' for c in server):
        raise ValueError('Provide the SQL hostname only, ending in .datawarehouse.fabric.microsoft.com')
    if any(c in user for c in ';{}\r\n'):
        raise ValueError('Invalid account name')
    if 'ODBC Driver 18 for SQL Server' not in pyodbc.drivers():
        raise RuntimeError('Microsoft ODBC Driver 18 for SQL Server is not installed.')
    tenant = tenant or user.rsplit('@', 1)[-1]
    if '@' not in user or not tenant:
        raise ValueError('Provide your Entra work account and, if needed, --tenant.')
    scope = 'https://database.windows.net/.default'
    print('Opening Microsoft sign-in in your browser...', flush=True)
    with InteractiveBrowserCredential(tenant_id=tenant, login_hint=user) as credential:
        record = credential.authenticate(scopes=[scope])
        if record.username.casefold() != user.casefold():
            raise RuntimeError('Signed in with a different account. Retry using the Fabric account.')
        token_bytes = credential.get_token(scope).token.encode('utf-16-le')
    token_struct = struct.pack('<I', len(token_bytes)) + token_bytes
    cs = ('DRIVER={ODBC Driver 18 for SQL Server};SERVER=tcp:'+server+',1433;DATABASE='+DATABASE+
          ';Encrypt=yes;TrustServerCertificate=no;')
    # With an access token do not include UID, PWD, Authentication or Trusted_Connection.
    cn = pyodbc.connect(cs, attrs_before={1256: token_struct}, timeout=60, autocommit=False)
    try:
        cur = cn.cursor()
        for row in rows:
            u, i = statements(row, True)
            cur.execute(u, (*row[1:], row[0]))
            cur.execute(i, (*row, row[0]))
        cur.execute("SELECT COUNT_BIG(*), COUNT_BIG(DISTINCT run_id), MAX(collected_at) FROM dbo.audit_pipeline_runs;")
        total, distinct, last_sync = cur.fetchone()
        if total != distinct:
            raise RuntimeError('Duplicate run IDs detected. Changes rolled back.')
        cn.commit()
        print(f'Warehouse rows: {total} | Unique runs: {distinct} | Duplicates: {total-distinct}')
        print(f'Last sync UTC: {last_sync}')
    except Exception:
        cn.rollback()
        raise
    finally:
        cn.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply', action='store_true', help='Also write directly via browser-acquired SQL access token')
    p.add_argument('--server', help='Warehouse SQL hostname')
    p.add_argument('--user', help='Microsoft Entra sign-in name')
    p.add_argument('--tenant', help='Entra tenant ID or verified domain; defaults to account domain')
    a = p.parse_args()
    if a.apply and not (a.server and a.user):
        p.error('--apply requires --server and --user')
    ws = item_id(WORKSPACE)
    pl = item_id(f'{WORKSPACE}/{PIPELINE}.DataPipeline')
    rows = normalize(fetch_runs(ws, pl))
    print(f'Retrieved {len(rows)} distinct runs')
    for status,count in sorted(Counter(r[2] for r in rows).items()):
        print(f'  {status}: {count}')
    if not rows:
        print('No runs found; no file or database changes made.')
        return
    folder = Path(__file__).resolve().parent / 'observability_private'
    folder.mkdir(exist_ok=True)
    path = folder / 'sync_pipeline_history.private.sql'
    write_sql(rows, path)
    print('SQL generated:', path)
    if a.apply:
        apply(rows, a.server, a.user, a.tenant)
        print('SUCCESS: Warehouse history synchronized.')
    else:
        print('Read-only collection completed. Execute the generated SQL in WH_Gold to persist the history.')
    print('Do not publish observability_private/ to GitHub.')


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        raise SystemExit('ERROR: '+str(e))
