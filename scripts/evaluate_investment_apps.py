"""Score the generic investing-app reader on the synthetic benchmark.

    python -m scripts.evaluate_investment_apps            # summary per split
    python -m scripts.evaluate_investment_apps --details  # every mismatch

The errors that matter: an installment counted that is not one (an order,
a redemption, an offer, a mismatch, a spoofed sender), a wrong amount, and
one installment counted twice. A purchase listed but not added is safe.
"""
import argparse
import json
from pathlib import Path

from src.investments import parse_mail, reconcile

FIXTURES = Path(__file__).resolve().parent.parent / 'fixtures' / 'investment_apps_benchmark' / 'emails.json'


def load():
    return json.loads(FIXTURES.read_text(encoding='utf-8'))


def outcome(cases):
    """{case id: (kind, fund, amount_minor, date, counted_as)} after parsing
    and reconciling every case together (a confirmation may prove another's
    installment)."""
    rows = [{'email_id': case['id'], 'sender': case['sender'], 'subject': case['subject'], 'body': case['body'],
             'auth_spf': case['auth']['spf'], 'auth_dmarc': case['auth']['dmarc']} for case in cases]
    parsed = parse_mail(rows)
    lines = reconcile(parsed)
    result = {case['id']: ('other', None, None, None, None) for case in cases}
    for email_id, _subject, _why in parsed.problems:
        result[email_id] = ('problem', None, None, None, None)
    for line in lines:
        counted = line.amount_minor is not None and line.check is not None
        for index, proof in enumerate(line.proofs):
            kind = 'installment' if counted else 'unverified'
            # The installment is named by its first proof: every email on it
            # shares that name, so "the same installment" is a shared name.
            result[proof['email_id']] = (kind, line.fund, line.amount_minor, line.trade_date.isoformat(),
                                         line.proofs[0]['email_id'])
    return result, lines


def score(cases, every):
    result, lines = outcome(every)
    totals = {'cases': len(cases), 'right': 0, 'false_counted': 0, 'wrong_amount': 0, 'missed': 0}
    mismatches = []
    for case in cases:
        gold = case['gold']
        kind, fund, amount, day, same_as = result[case['id']]
        expected = {'installment': 'installment', 'unverified': 'unverified', 'mismatch': 'problem',
                    'spoofed': 'problem', 'order': 'other', 'other': 'other'}[gold['kind']]
        ok = kind == expected
        if expected in ('installment', 'unverified'):
            ok = ok and (fund, amount, day) == (gold['fund'], gold['amount_minor'], gold['date'])
            if gold['same_as']:
                # One installment, two emails: both carry the same installment name.
                ok = ok and same_as == result[gold['same_as']][4]
        if kind == 'installment' and expected != 'installment':
            totals['false_counted'] += 1
        if kind == 'installment' and expected == 'installment' and amount != gold['amount_minor']:
            totals['wrong_amount'] += 1
        if expected == 'installment' and kind != 'installment':
            totals['missed'] += 1
        totals['right'] += ok
        if not ok:
            mismatches.append((case['id'], gold, result[case['id']]))
    counted = [line for line in lines if line.check is not None]
    totals['counted_lines'] = len(counted)
    return totals, mismatches


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--details', action='store_true')
    parser.add_argument('--split', choices=('tuning', 'held_out'))
    args = parser.parse_args()
    every = load()
    for split in (args.split,) if args.split else ('tuning', 'held_out'):
        totals, mismatches = score([case for case in every if case['split'] == split], every)
        print(f"== {split}: {totals['right']}/{totals['cases']} right; counted when it should not be "
              f"{totals['false_counted']}, wrong amounts {totals['wrong_amount']}, installments missed {totals['missed']}")
        if args.details:
            for item in mismatches:
                print('   x', item[0], 'expected', item[1], 'got', item[2])


if __name__ == '__main__':
    main()
