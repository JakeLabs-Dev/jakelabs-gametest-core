"""Report formatting shared by the offline JLabs QA cases."""

import json


def build_report(case, checks, evidence):
    statuses = {status for status, _ in checks.values()}
    overall = 'FAIL' if 'FAIL' in statuses else 'UNVERIFIED' if 'UNVERIFIED' in statuses else 'PASS'
    return {
        'case': case['id'], 'revision': case['revision'], 'status': overall,
        'checks': [{'name': name, 'status': status, 'detail': detail}
                   for name, (status, detail) in checks.items()],
        'evidence': evidence,
    }


def print_report(report, *, as_json):
    if as_json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{report['status']} {report['case']} r{report['revision']}")
        for check in report['checks']:
            print(f"  {check['status']} {check['name']} - {check['detail']}")
        for name, path in report['evidence'].items():
            print(f'  {name}: {path}')
    return {'PASS': 0, 'FAIL': 1, 'UNVERIFIED': 2}[report['status']]
