"""Score the bank-alert reader on the synthetic benchmark, per split.

    python -m scripts.evaluate_bank_alerts            # both splits, summary
    python -m scripts.evaluate_bank_alerts --details  # every mismatch

A wrong amount and money in read as money out are the errors that matter;
a fact reported missing (the alert then waits for your check) is safe.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path

from src.bank_alerts import read_alert

FIXTURES = Path(__file__).resolve().parent.parent / 'fixtures' / 'bank_alerts_benchmark' / 'emails.json'
FIELDS = ('direction', 'amount_minor', 'currency', 'method', 'payee', 'account', 'reference', 'date')


def load():
    return json.loads(FIXTURES.read_text(encoding='utf-8'))


def predicted(case):
    received = datetime.fromisoformat(case['received'].replace('Z', '+00:00'))
    reading = read_alert(case['sender'], case['subject'], case['body'], received, case['auth'])
    if reading is None:
        return None, {'is_alert': False}
    return reading, {'is_alert': True, 'auth_failed': not reading.sender_verified, 'direction': reading.direction,
                     'amount_minor': reading.amount_minor, 'currency': reading.currency, 'method': reading.method,
                     'payee': reading.payee, 'account': reading.account, 'reference': reading.reference,
                     'date': reading.day.isoformat() if reading.day_from_email else None, 'missing': reading.missing}


def score(cases):
    totals = {'cases': len(cases), 'gate_right': 0, 'alerts': 0, 'wrong_amount': 0, 'missing_amount': 0,
              'wrong_direction': 0, 'in_read_as_out': 0, 'auth_right': 0, 'fields': {name: [0, 0] for name in FIELDS}}
    mismatches = []
    for case in cases:
        gold = case['gold']
        _, got = predicted(case)
        if got['is_alert'] == gold['is_alert']:
            totals['gate_right'] += 1
        else:
            mismatches.append((case['id'], 'is_alert', gold['is_alert'], got['is_alert']))
        if not gold['is_alert'] or not got['is_alert']:
            continue
        totals['alerts'] += 1
        totals['auth_right'] += got['auth_failed'] == gold['auth_failed']
        if got['amount_minor'] is None:
            totals['missing_amount'] += 1
        elif got['amount_minor'] != gold['amount_minor']:
            totals['wrong_amount'] += 1
        if got['direction'] != gold['direction']:
            totals['wrong_direction'] += 1
            if gold['direction'] == 'in' and got['direction'] == 'out':
                totals['in_read_as_out'] += 1
        for name in FIELDS:
            totals['fields'][name][1] += 1
            if got[name] == gold[name]:
                totals['fields'][name][0] += 1
            else:
                mismatches.append((case['id'], name, gold[name], got[name]))
    return totals, mismatches


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--details', action='store_true')
    parser.add_argument('--split', choices=('tuning', 'held_out'))
    args = parser.parse_args()
    cases = load()
    for split in (args.split,) if args.split else ('tuning', 'held_out'):
        totals, mismatches = score([case for case in cases if case['split'] == split])
        print(f"== {split}: {totals['cases']} emails, gate right {totals['gate_right']}/{totals['cases']}, "
              f"{totals['alerts']} alerts read")
        print(f"   wrong amounts {totals['wrong_amount']}, amounts missing {totals['missing_amount']}, "
              f"wrong direction {totals['wrong_direction']} (money in read as out: {totals['in_read_as_out']}), "
              f"sender check right {totals['auth_right']}/{totals['alerts']}")
        print('   ' + ', '.join(f'{name} {right}/{total}' for name, (right, total) in totals['fields'].items()))
        if args.details:
            for item in mismatches:
                print('   x', *item)


if __name__ == '__main__':
    main()
