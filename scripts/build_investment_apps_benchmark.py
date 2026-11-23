"""Write the synthetic investing-app benchmark (CC0).

Every name, folio, fund choice, amount and date below is invented. The
wordings follow the way Indian investing apps and fund houses commonly
confirm a mutual-fund purchase (an amount, a fund, units, a NAV and a date),
written for this project; no real email was copied.

Split:
- `tuning`: Groww and Kuvera layouts. The reader may be tuned on these.
- `held_out`: Zerodha Coin, Paytm Money, ET Money, INDmoney, Upstox and a
  fund house's own confirmation. Written and committed before the reader
  existed; never used to tune it.

`gold.kind`:
- installment: a purchase confirmed with units and NAV (counted once proved)
- unverified: a purchase with an amount but no units and NAV (listed, not added)
- mismatch: units x NAV does not equal the amount (not counted, reported)
- order: an order placed, not yet allotted (never counted)
- other: a redemption, a newsletter, an offer (never an installment)
- spoofed: failed sender authentication (never counted, reported)
`gold.same_as`: this email confirms the same installment as another case.

Run: python -m scripts.build_investment_apps_benchmark
"""
from decimal import ROUND_HALF_UP, Decimal
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'fixtures' / 'investment_apps_benchmark'
PASS = {'spf': 'pass', 'dkim': 'pass', 'dmarc': 'pass'}
FAIL = {'spf': 'fail', 'dkim': 'none', 'dmarc': 'fail'}


def units(amount, nav):
    return str((Decimal(amount) / Decimal(nav)).quantize(Decimal('0.001'), rounding=ROUND_HALF_UP))


def gold(kind, fund=None, amount_minor=None, date=None, same_as=None):
    return {'kind': kind, 'fund': fund, 'amount_minor': amount_minor, 'date': date, 'same_as': same_as}


U1 = units('1000', '84.2245')
CASES = [
    # --- tuning: Groww ---------------------------------------------------------------
    ('groww-sip-allotted', 'tuning', 'Groww <noreply@groww.in>', 'SIP installment successful: Parag Parikh Flexi Cap Fund',
     f"Hi Asha,\n\nYour SIP installment of ₹1,000.00 for Parag Parikh Flexi Cap Fund Direct Growth has been processed.\n\n"
     f"Units allotted: {U1}\nNAV: ₹84.2245 (as on 05 Nov 2026)\nFolio number: 91827364/55\nAmount: ₹1,000.00\n\nHappy investing,\nTeam Groww",
     '2026-11-06T09:00:00Z', PASS, gold('installment', 'PPFAS', 100000, '2026-11-05')),
    ('groww-order-placed', 'tuning', 'Groww <noreply@groww.in>', 'Your SIP order is placed',
     "Hi Asha,\n\nYour SIP order of ₹500 for Axis Bluechip Fund Direct Growth has been placed. Units will be allotted in "
     "2-3 working days.\nOrder ID: GRW2611050001", '2026-11-05T04:00:00Z', PASS, gold('order')),
    ('groww-nfo-offer', 'tuning', 'Groww <updates@groww.in>', 'New fund offer: invest from ₹100',
     "Hi Asha,\n\nA new fund offer is open till 20 Nov 2026. Start a SIP from just ₹100 and build wealth. Invest now.",
     '2026-11-07T04:00:00Z', PASS, gold('other')),
    ('groww-units-mismatch', 'tuning', 'Groww <noreply@groww.in>', 'SIP installment successful: Quant Small Cap Fund',
     "Hi Asha,\n\nYour SIP installment of ₹2,000.00 for Quant Small Cap Fund Direct Growth has been processed.\n\n"
     "Units allotted: 9.000\nNAV: ₹250.1000 (as on 08 Nov 2026)\nFolio number: 55667788\nAmount: ₹2,000.00",
     '2026-11-09T09:00:00Z', PASS, gold('mismatch')),
    ('groww-redemption', 'tuning', 'Groww <noreply@groww.in>', 'Redemption processed',
     "Hi Asha,\n\nYour redemption of 5.000 units of HDFC Liquid Fund Direct Growth for ₹25,012.40 has been processed. "
     "The amount will be credited to your bank account in 1-2 working days.", '2026-11-10T09:00:00Z', PASS, gold('other')),
    # --- tuning: Kuvera --------------------------------------------------------------
    ('kuvera-processed', 'tuning', 'Kuvera <transactions@kuvera.in>', 'Your investment has been processed',
     f"Hello Asha,\n\nInvestment of Rs. 500 in Axis Bluechip Fund - Direct Plan - Growth has been processed.\n"
     f"{units('500', '121.2700')} units allotted @ NAV 121.2700 on 07-11-2026.\n\nTeam Kuvera",
     '2026-11-08T05:00:00Z', PASS, gold('installment', 'Axis', 50000, '2026-11-07')),
    ('kuvera-no-units', 'tuning', 'Kuvera <transactions@kuvera.in>', 'Investment successful',
     "Hello Asha,\n\nYour investment of ₹2,000 in Mirae Asset Large Cap Fund Direct Growth was successful on 08 Nov 2026. "
     "Units will be updated in your portfolio shortly.", '2026-11-08T12:00:00Z', PASS,
     gold('unverified', 'Mirae', 200000, '2026-11-08')),
    # --- held out ------------------------------------------------------------------------
    ('coin-allotted', 'held_out', 'Coin by Zerodha <no-reply@zerodha.net>', 'Allotment confirmation',
     f"Dear investor,\n\nAllotment confirmation\nFund: HDFC Index Fund Nifty 50 Plan Direct Growth\n"
     f"Units: {units('2000', '210.2800')}\nNAV: 210.2800\nAmount: Rs. 2,000.00\nAllotment date: 10/11/2026\n\nTeam Zerodha",
     '2026-11-11T06:00:00Z', PASS, gold('installment', 'HDFC', 200000, '2026-11-10')),
    ('coin-order', 'held_out', 'Coin by Zerodha <no-reply@zerodha.net>', 'Order placed',
     "Dear investor,\n\nYour order for Nippon India Index Fund Sensex Plan Direct Growth has been placed. "
     "Order ID: 261110000123. Amount: Rs. 1,000.00", '2026-11-10T04:00:00Z', PASS, gold('order')),
    ('paytm-money-sip', 'held_out', 'Paytm Money <no-reply@paytmmoney.com>', 'Units allotted for your SIP',
     f"Hi Asha,\n\nUnits allotted for your SIP\nScheme Name: SBI Small Cap Fund Direct Growth\nAmount Invested: ₹1,500\n"
     f"NAV: ₹178.43\nUnits Allotted: {units('1500', '178.43')}\nNAV Date: 12-Nov-2026", '2026-11-13T06:00:00Z', PASS,
     gold('installment', 'SBI', 150000, '2026-11-12')),
    ('paytm-money-mismatch', 'held_out', 'Paytm Money <no-reply@paytmmoney.com>', 'Units allotted for your SIP',
     "Hi Asha,\n\nUnits allotted for your SIP\nScheme Name: UTI Nifty 50 Index Fund Direct Growth\nAmount Invested: ₹1,000\n"
     "NAV: ₹160.00\nUnits Allotted: 7.000\nNAV Date: 12-Nov-2026", '2026-11-13T07:00:00Z', PASS, gold('mismatch')),
    ('etmoney-purchase', 'held_out', 'ET Money <alerts@etmoney.com>', 'Your purchase is complete',
     f"Hi Asha,\n\nYour purchase of ₹3,000 in Tata Digital India Fund - Direct Growth is complete. You have been allotted "
     f"{units('3000', '55.2275')} units at a NAV of ₹55.2275 on 13 Nov 2026.", '2026-11-14T06:00:00Z', PASS,
     gold('installment', 'Tata', 300000, '2026-11-13')),
    ('indmoney-sip', 'held_out', 'INDmoney <care@indmoney.com>', 'SIP successful',
     f"SIP successful! ₹750 invested in Kotak Emerging Equity Fund Direct Growth.\nUnits: {units('750', '122.4900')} | "
     f"NAV: ₹122.4900 | Date: 14 Nov 2026", '2026-11-14T10:00:00Z', PASS, gold('installment', 'Kotak', 75000, '2026-11-14')),
    ('fundhouse-same-installment', 'held_out', 'PPFAS Mutual Fund <no-reply@ppfas.com>', 'Transaction confirmation - Folio 91827364',
     f"Dear Investor,\n\nWe have allotted {U1} units in Parag Parikh Flexi Cap Fund - Direct Plan - Growth at NAV 84.2245 for "
     f"your purchase of Rs. 1,000.00 on 05-11-2026.\nFolio: 91827364", '2026-11-06T12:00:00Z', PASS,
     gold('installment', 'PPFAS', 100000, '2026-11-05', same_as='groww-sip-allotted')),
    ('upstox-newsletter', 'held_out', 'Upstox <newsletter@upstox.com>', 'Markets this week',
     "Markets rallied this week. Top mutual funds returned up to 32% in a year. Start a SIP of ₹500 today.",
     '2026-11-15T04:00:00Z', PASS, gold('other')),
    ('groww-spoofed', 'held_out', 'Groww <noreply@groww.in>', 'SIP installment successful: Bonus Fund',
     f"Your SIP installment of ₹5,000.00 for Bonus Growth Fund has been processed.\nUnits allotted: {units('5000', '100.0000')}\n"
     "NAV: ₹100.0000 (as on 15 Nov 2026)\nAmount: ₹5,000.00", '2026-11-15T09:00:00Z', FAIL, gold('spoofed')),
]


def build():
    emails = [{'id': case_id, 'split': split, 'sender': sender, 'subject': subject, 'body': body, 'received': received,
               'auth': auth, 'gold': expected} for case_id, split, sender, subject, body, received, auth, expected in CASES]
    assert len({item['id'] for item in emails}) == len(emails)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'emails.json').write_text(json.dumps(emails, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    (OUT / 'provenance.json').write_text(json.dumps({
        'name': 'MailMind synthetic investing-app benchmark', 'license': 'CC0-1.0',
        'generator': 'scripts/build_investment_apps_benchmark.py', 'cases': len(emails),
        'splits': {split: sum(1 for item in emails if item['split'] == split) for split in ('tuning', 'held_out')},
        'frozen': '2026-11-23, before the generic investing-app reader was written',
        'notes': 'Invented confirmations in the common shape of Indian investing apps and fund houses; no real email copied.',
    }, indent=1) + '\n', encoding='utf-8')
    (OUT / 'LICENSE.txt').write_text(
        'The synthetic investing-app benchmark in this folder is dedicated to the public domain under CC0 1.0:\n'
        'https://creativecommons.org/publicdomain/zero/1.0/\n', encoding='utf-8')
    return emails


if __name__ == '__main__':
    print(len(build()), 'cases written')
