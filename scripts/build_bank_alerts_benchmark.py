"""Write the synthetic bank-alert benchmark (CC0).

Every name, account ending, payment address and reference below is invented.
The layouts follow real Indian bank alert emails: the HDFC UPI layout comes
from a relative's alerts that the owner shared (structure only, every value
replaced), and the other banks' wordings from the public descriptions in
akhilnarang/bank-email-parser (MIT), rewritten with new values.

Split:
- `tuning`: HDFC and ICICI. The bank-alert reader may be tuned on these.
- `held_out`: Kotak, SBI, SBI Card, Axis, Yes Bank, IDFC FIRST and a fake
  sender. They were written and committed before the reader existed and are
  never used to tune it: they measure whether it reads banks it never saw.

`gold` per case:
- is_alert: a transaction alert from a bank (False: offers, statements,
  lookalike senders; those stay with the receipt reader or are ignored)
- auth_failed: the email failed sender authentication (never counted)
- direction: out | in | declined
- amount_minor, currency, method, payee, account (last digits), reference,
  date (ISO; None = the email gives none, the arrival date is used)
- kind (purchase, transfer, investment, refund, credit) and category, where
  the owner's decisions fix it (wallet top-ups, paid to a person, Jio
  through a fund-collection address is an investment)

Run: python -m scripts.build_bank_alerts_benchmark
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'fixtures' / 'bank_alerts_benchmark'

HDFC_FOOTER = ("If you did not authorize this transaction, please report it immediately at:\n"
               "a. When in India (Toll free): 1800 258 6161\n"
               "b. When abroad: 9122 61606160\n"
               "c. Or SMS 'BLOCK UPI' to 7308080808.\n\n"
               "We're here to support you in every step of the way.\n\nWarm regards,\nHDFC Bank")
HDFC_HEAD = "Go big with 10,000+ offers on Loans | Cards | Accounts | EASYEMI\nExplore Now>>\n\nDear Customer,\n\nGreetings from HDFC Bank!\n\n"
PASS = {'spf': 'pass', 'dkim': 'pass', 'dmarc': 'pass'}
FAIL = {'spf': 'fail', 'dkim': 'none', 'dmarc': 'fail'}


def hdfc_upi(amount, vpa, name, day, ref):
    return (HDFC_HEAD + f"Rs.{amount} is debited from your account ending 4821 towards VPA {vpa} ({name}) on {day}.\n\n"
            f"UPI transaction reference no.: {ref}.\n\n" + HDFC_FOOTER)


def gold(direction, amount_minor, method, payee, account, reference, day, kind, category=None, currency='INR',
         is_alert=True, auth_failed=False):
    return {'is_alert': is_alert, 'auth_failed': auth_failed, 'direction': direction, 'amount_minor': amount_minor,
            'currency': currency, 'method': method, 'payee': payee, 'account': account, 'reference': reference,
            'date': day, 'kind': kind, 'category': category}


NOT_ALERT = {'is_alert': False}

CASES = [
    # --- tuning: HDFC ------------------------------------------------------------
    ('hdfc-upi-merchant', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'You have done a UPI txn. Check details!',
     hdfc_upi('1630.00', '********play@okpayaxis', 'Google India Digital Services Pvt Ltd', '19-10-26', '629384710562'),
     '2026-10-19T09:12:00Z', PASS,
     gold('out', 163000, 'upi', 'Google India Digital Services Pvt Ltd', '4821', '629384710562', '2026-10-19', 'purchase')),
    ('hdfc-upi-person', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'You have done a UPI txn. Check details!',
     hdfc_upi('475.00', '********01-1@nyes', 'RAHUL VERMA', '24-10-26', '629701928374'),
     '2026-10-24T13:40:00Z', PASS,
     gold('out', 47500, 'upi', 'RAHUL VERMA', '4821', '629701928374', '2026-10-24', 'purchase', 'paid_to_person')),
    ('hdfc-upi-wallet', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.bank.in>', 'You have done a UPI txn. Check details!',
     hdfc_upi('320.68', '****************load@apl', 'Amazon Pay Balance', '20-10-26', '629455501234'),
     '2026-10-20T07:05:00Z', PASS,
     gold('out', 32068, 'upi', 'Amazon Pay Balance', '4821', '629455501234', '2026-10-20', 'purchase', 'wallet_topups')),
    ('hdfc-upi-jio', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'You have done a UPI txn. Check details!',
     hdfc_upi('13428.00', '************.bti@validicici', 'Jio Platforms Limite', '27-10-26', '630012345678'),
     '2026-10-27T05:30:00Z', PASS,
     gold('out', 1342800, 'upi', 'Jio Platforms Limite', '4821', '630012345678', '2026-10-27', 'investment', 'investments')),
    ('hdfc-upi-youtube', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'You have done a UPI txn. Check details!',
     hdfc_upi('119.00', '*******1.bd@axisbank', 'YouTube', '01-11-26', '630511122233'),
     '2026-11-01T06:00:00Z', PASS,
     gold('out', 11900, 'upi', 'YouTube', '4821', '630511122233', '2026-11-01', 'purchase', 'entertainment')),
    ('hdfc-upi-lic', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'You have done a UPI txn. Check details!',
     hdfc_upi('12130.00', '********desk@hdfcbank', 'LIC BILLDESK', '03-11-26', '630722233344'),
     '2026-11-03T10:15:00Z', PASS,
     gold('out', 1213000, 'upi', 'LIC BILLDESK', '4821', '630722233344', '2026-11-03', 'purchase', 'insurance')),
    ('hdfc-upi-credit', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'You have received money via UPI',
     "Dear Customer,\n\nRs.2500.00 has been credited to account **4821 from VPA priya.s@okicici (PRIYA SHARMA) on 02-11-26.\n\n"
     "Your UPI transaction reference number is 630112233445.\n\n" + HDFC_FOOTER,
     '2026-11-02T15:20:00Z', PASS,
     gold('in', 250000, 'upi', 'PRIYA SHARMA', '4821', '630112233445', '2026-11-02', 'credit')),
    ('hdfc-card-spend', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'Alert : Update on your HDFC Bank Credit Card',
     "Dear Card Member,\n\nThank you for using your HDFC Bank Credit Card.\n\n"
     "Rs.1499.00 is debited from your HDFC Bank Credit Card ending 7710 towards SWIGGY on 05 Nov, 2026 at 20:14:09.\n\n"
     "Authorization code: 551902\n\n" + HDFC_FOOTER,
     '2026-11-05T14:44:00Z', PASS,
     gold('out', 149900, 'card', 'SWIGGY', '7710', '551902', '2026-11-05', 'purchase', 'food_delivery')),
    ('hdfc-card-new-layout', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'You have done a transaction on your HDFC Bank Credit Card',
     "Dear Card Member,\n\nThank you for using your HDFC Bank Credit Card ending in 7710 .You made a transaction of Rs. 422.00 "
     "at ZEPTO MARKETPLACE on 06-11-2026 17:18:47 . Authorization code: 482913\n\n" + HDFC_FOOTER,
     '2026-11-06T11:48:47Z', PASS,
     gold('out', 42200, 'card', 'ZEPTO MARKETPLACE', '7710', '482913', '2026-11-06', 'purchase', 'groceries')),
    ('hdfc-card-reversal', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'Transaction reversal on your HDFC Bank Credit Card',
     "Dear Card Member,\n\nA transaction reversal of Rs. 299.00 has been initiated to your HDFC Bank Credit Card ending 7710 "
     "From Merchant: MYNTRA Date Time: 08 Nov, 2026 at 11:02:33\n\n" + HDFC_FOOTER,
     '2026-11-08T05:32:33Z', PASS,
     gold('in', 29900, 'card', 'MYNTRA', '7710', None, '2026-11-08', 'refund')),
    ('hdfc-neft-no-date', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'Funds transferred via NEFT',
     "Dear Customer,\n\nRs. 15000.00 has been deducted from your HDFC Bank account ending in XX4821 for a transfer to payee "
     "Anil Kumar via NEFT using HDFC Bank Online Banking.\n\n" + HDFC_FOOTER,
     '2026-11-09T04:00:00Z', PASS,
     gold('out', 1500000, 'neft', 'Anil Kumar', '4821', None, None, 'purchase', 'paid_to_person')),
    ('hdfc-loan-offer', 'tuning', 'HDFC Bank <offers@hdfcbank.net>', 'Pre-approved personal loan just for you',
     "Dear Customer,\n\nGet a pre-approved personal loan of up to Rs.5,00,000 at attractive rates. Instant disbursal in 10 seconds. "
     "Apply now through NetBanking.\n\nT&C apply.", '2026-11-10T03:00:00Z', PASS, NOT_ALERT),
    ('hdfc-spoofed', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'You have done a UPI txn. Check details!',
     hdfc_upi('9999.00', '********pay@ybl', 'PRIZE CLAIM DESK', '11-11-26', '631000000001'),
     '2026-11-11T08:00:00Z', FAIL,
     gold('out', 999900, 'upi', 'PRIZE CLAIM DESK', '4821', '631000000001', '2026-11-11', None, auth_failed=True)),
    ('hdfc-statement', 'tuning', 'HDFC Bank Credit Cards <emailstatements.cards@hdfcbank.net>', 'Your HDFC Bank Credit Card statement',
     "Dear Card Member,\n\nYour credit card statement for the period ending 10 Nov 2026 is attached.\n\n"
     "Total Amount Due: Rs. 8,450.00\nMinimum Amount Due: Rs. 430.00\nPayment Due Date: 28 Nov 2026",
     '2026-11-11T09:00:00Z', PASS, NOT_ALERT),
    ('hdfc-declined', 'tuning', 'HDFC Bank InstaAlerts <alerts@hdfcbank.net>', 'Transaction declined',
     "Dear Customer,\n\nYour transaction of Rs.2,000.00 on HDFC Bank Debit Card ending 3301 at AMAZON has been declined due to "
     "insufficient balance.\n\n" + HDFC_FOOTER,
     '2026-11-12T12:00:00Z', PASS,
     gold('declined', 200000, 'card', 'AMAZON', '3301', None, None, None)),
    # --- tuning: ICICI -------------------------------------------------------------
    ('icici-cc-spend', 'tuning', 'ICICI Bank <credit_cards@icicibank.com>', 'Transaction alert for your ICICI Bank Credit Card',
     "Dear Customer,\n\nYour ICICI Bank Credit Card XX5521 has been used for a transaction of INR 2,349.00 on Nov 12, 2026 at "
     "18:42:10. Info: AMAZON PAY INDIA PRIVATE. The Available Credit Limit on your card is INR 47,651.00 and Total Credit "
     "Limit is INR 50,000.00.\n\nIn case you have not done this transaction, please call 18002662.",
     '2026-11-12T13:12:10Z', PASS,
     gold('out', 234900, 'card', 'AMAZON PAY INDIA PRIVATE', '5521', None, '2026-11-12', 'purchase', 'shopping')),
    ('icici-acct-upi-person', 'tuning', 'ICICI Bank <customercare@icicibank.com>', 'Transaction alert for your ICICI Bank account',
     "Dear Customer,\n\nYour ICICI Bank Account XX214 has been debited with INR 5,000.00 on 03-Nov-26. "
     "Info: UPI/630791234567/rentpay@ybl/RAJESH NAIR. The Available Balance is INR 23,410.55.",
     '2026-11-03T04:30:00Z', PASS,
     gold('out', 500000, 'upi', 'RAJESH NAIR', '214', '630791234567', '2026-11-03', 'purchase', 'paid_to_person')),
    ('icici-salary', 'tuning', 'ICICI Bank <customercare@icicibank.com>', 'Transaction alert for your ICICI Bank account',
     "Dear Customer,\n\nYour ICICI Bank Account XX214 has been credited with INR 45,000.00 on 01-Nov-26. "
     "Info: NEFT-ACME0011223-ACME SOFTWARE PVT LTD. The Available Balance is INR 68,410.55.",
     '2026-11-01T05:00:00Z', PASS,
     gold('in', 4500000, 'neft', 'ACME SOFTWARE PVT LTD', '214', 'ACME0011223', '2026-11-01', 'credit')),
    ('icici-imps', 'tuning', 'ICICI Bank <customercare@icicibank.com>', 'Transaction alert: IMPS payment',
     "Dear Customer,\n\nYou have made an online IMPS payment of Rs. 3,000.00 towards Meena Iyer on Nov 10, 2026 at 09:15 hours "
     "from your ICICI Bank Savings Account XXXX0214. The Transaction ID is 631009876543.",
     '2026-11-10T03:45:00Z', PASS,
     gold('out', 300000, 'imps', 'Meena Iyer', '0214', '631009876543', '2026-11-10', 'purchase', 'paid_to_person')),
    ('icici-cc-refund', 'tuning', 'ICICI Bank <credit_cards@icicibank.com>', 'Refund credited to your ICICI Bank Credit Card',
     "Dear Customer,\n\nWe have received merchant credit refund on your ICICI Bank Credit Card XX5521 for INR 799.00 on "
     "14-Nov-26 from FLIPKART.", '2026-11-14T06:00:00Z', PASS,
     gold('in', 79900, 'card', 'FLIPKART', '5521', None, '2026-11-14', 'refund')),
    ('icici-cc-payment', 'tuning', 'ICICI Bank <credit_cards@icicibank.com>', 'Payment received on your ICICI Bank Credit Card',
     "Dear Customer,\n\nWe have received payment of INR 12,500.00 on your ICICI Bank Credit Card account XX5521 on 15-Nov-26. "
     "Thank you.", '2026-11-15T06:00:00Z', PASS,
     gold('in', 1250000, 'card', None, '5521', None, '2026-11-15', 'transfer', 'card_payment')),
    ('icici-mf-upi', 'tuning', 'ICICI Bank <customercare@icicibank.com>', 'Transaction alert for your ICICI Bank account',
     "Dear Customer,\n\nYour ICICI Bank Account XX214 has been debited with INR 2,000.00 on 05-Nov-26. "
     "Info: UPI/630955566677/ppfas.mf@validicici/PPFAS MUTUAL FUND. The Available Balance is INR 21,410.55.",
     '2026-11-05T04:30:00Z', PASS,
     gold('out', 200000, 'upi', 'PPFAS MUTUAL FUND', '214', '630955566677', '2026-11-05', 'investment', 'investments')),
    ('icici-card-upgrade-offer', 'tuning', 'ICICI Bank <offers@icicibank.com>', 'Upgrade to a premium credit card',
     "Dear Customer,\n\nUpgrade to the ICICI Bank Sapphiro Credit Card and earn rewards worth Rs. 10,000 every year. "
     "Apply now.", '2026-11-15T09:00:00Z', PASS, NOT_ALERT),
    ('icici-atm', 'tuning', 'ICICI Bank <customercare@icicibank.com>', 'Transaction alert for your ICICI Bank account',
     "Dear Customer,\n\nYour ICICI Bank Account XX214 has been debited with INR 2,000.00 on 16-Nov-26. "
     "Info: ATM CASH WDL/S1AW0123/MG ROAD. The Available Balance is INR 19,410.55.",
     '2026-11-16T11:00:00Z', PASS,
     gold('out', 200000, 'atm', None, '214', None, '2026-11-16', 'purchase', 'cash_withdrawal')),
    # --- held out: Kotak -------------------------------------------------------------
    ('kotak-upi-out', 'held_out', 'Kotak Mahindra Bank <BankAlerts@kotak.com>', 'UPI payment successful',
     "Dear Customer,\n\nYou have successfully made a UPI payment of Rs. 250.00 towards ZOMATO through the Kotak811 App.\n"
     "UPI ID: zomato.payu@axisbank\nDate: 12/11/2026\nUPI Reference Number: 631234567890\n\nRegards,\nKotak Mahindra Bank",
     '2026-11-12T15:00:00Z', PASS,
     gold('out', 25000, 'upi', 'ZOMATO', None, '631234567890', '2026-11-12', 'purchase', 'food_delivery')),
    ('kotak-upi-in', 'held_out', 'Kotak Mahindra Bank <BankAlerts@kotak.bank.in>', 'You have received money',
     "Dear Customer,\n\nYou've received a UPI Credit in your Kotak A/c (XX9031)\nAmount: Rs. 1,200.00\n"
     "Sender: ANITA DESAI (anita.d@okaxis)\nUPI Reference Number (RRN): 631298765432\nDate: 13-Nov-26",
     '2026-11-13T10:00:00Z', PASS,
     gold('in', 120000, 'upi', 'ANITA DESAI', '9031', '631298765432', '2026-11-13', 'credit')),
    ('kotak-cc-spend', 'held_out', 'Kotak Mahindra Bank <creditcardalerts@kotak.com>', 'Kotak Credit Card transaction alert',
     "Dear Customer,\n\nRs. 3,560.00 spent at RELIANCE DIGITAL on 14/11/2026 at 19:20:45 using your Kotak Credit Card XX7742. "
     "Your available credit limit is Rs. 96,440.00.", '2026-11-14T13:50:45Z', PASS,
     gold('out', 356000, 'card', 'RELIANCE DIGITAL', '7742', None, '2026-11-14', 'purchase', 'shopping')),
    ('kotak-dc-refund', 'held_out', 'Kotak Mahindra Bank <BankAlerts@kotak.com>', 'Amount credited to your account',
     "Dear Customer,\n\nThe amount of Rs. 89.00 has been credited to your Kotak Bank Account XXXXXX9031 against your recent "
     "Debit Card transaction with RRN 631455512345.", '2026-11-15T07:00:00Z', PASS,
     gold('in', 8900, 'card', None, '9031', '631455512345', None, 'refund')),
    ('kotak-nach', 'held_out', 'Kotak Mahindra Bank <BankAlerts@kotak.com>', 'Your account has been debited',
     "Dear Customer,\n\nYour account XX9031 has been debited towards NACH/ECS transaction.\nBeneficiary: BAJAJ FINANCE LTD\n"
     "Amount: Rs. 4,215.00\nTransaction date: 05-Nov-2026\n\nThis is a system generated mail.",
     '2026-11-05T02:00:00Z', PASS,
     gold('out', 421500, 'nach', 'BAJAJ FINANCE LTD', '9031', None, '2026-11-05', 'purchase', 'emi_loans')),
    ('kotak-spoofed', 'held_out', 'Kotak Mahindra Bank <BankAlerts@kotak.com>', 'UPI payment successful',
     "Dear Customer,\n\nYou have successfully made a UPI payment of Rs. 5,000.00 towards REWARD CENTRE through the Kotak811 App.\n"
     "UPI ID: reward.centre@ybl\nDate: 16/11/2026\nUPI Reference Number: 631600000002",
     '2026-11-16T15:00:00Z', FAIL,
     gold('out', 500000, 'upi', 'REWARD CENTRE', None, '631600000002', '2026-11-16', None, auth_failed=True)),
    # --- held out: SBI and SBI Card ------------------------------------------------
    ('sbicard-spend', 'held_out', 'SBI Card <onlinesbicard@sbicard.com>', 'Transaction Alert from SBI Card',
     "Dear Cardholder,\n\nRs.1,250.00 spent on your SBI Credit Card ending 6604 at BIGBASKET on 09/11/26.\n\n"
     "If not done by you, call 39 02 02 02.", '2026-11-09T08:00:00Z', PASS,
     gold('out', 125000, 'card', 'BIGBASKET', '6604', None, '2026-11-09', 'purchase', 'groceries')),
    ('sbicard-fx', 'held_out', 'SBI Card <onlinesbicard@sbicard.com>', 'Transaction Alert from SBI Card',
     "Dear Cardholder,\n\nThis is to inform you that, USD15.99 spent on your SBI Credit Card ending 6604 at NETFLIX.COM "
     "on 10/11/26.", '2026-11-10T08:00:00Z', PASS,
     gold('out', 1599, 'card', 'NETFLIX.COM', '6604', None, '2026-11-10', 'purchase', 'entertainment', currency='USD')),
    ('sbicard-emandate', 'held_out', 'SBI Card <onlinesbicard@sbicard.com>', 'E-mandate transaction on your SBI Card',
     "Dear Cardholder,\n\nTransaction of Rs.199.00 at SPOTIFY against E-mandate (SiHub ID - XK29PL7Q) registered by you at "
     "merchant has been debited to your SBI Credit Card ending 6604 on 11-11-26.", '2026-11-11T02:00:00Z', PASS,
     gold('out', 19900, 'card', 'SPOTIFY', '6604', 'XK29PL7Q', '2026-11-11', 'purchase', 'entertainment')),
    ('sbi-neft-in', 'held_out', 'State Bank of India <donotreply.sbiinb@alerts.sbi.co.in>', 'NEFT credit to your account',
     "Dear Customer,\n\nYour account has been credited for NEFT received as per the details given below\n"
     "Credited to Your A/c: XX5520\nAmount: INR 8,000.00\nUTR No.: SBIN426311234567\nDate: 12/11/2026\n"
     "Sent by: Mr KARAN MEHTA\nSender Bank IFSC: HDFC0001234", '2026-11-12T09:00:00Z', PASS,
     gold('in', 800000, 'neft', 'KARAN MEHTA', '5520', 'SBIN426311234567', '2026-11-12', 'credit')),
    ('sbi-debit-card-table', 'held_out', 'State Bank of India <donotreply.sbiatm@alerts.sbi.bank.in>', 'Transaction alert for your SBI Debit Card',
     "Dear Customer,\n\nThank you for using your SBI Debit Card. Details of the transaction:\n"
     "Terminal Owner Name: DMART AVENUE\nDate & Time: Nov 13, 2026, 15:58\nTransaction Number: 631700000123\n"
     "Amount (INR): 1,842.00\nLast 4 Digit of Card: X5520\nTransaction Type: PURCHASE\nChannel: POS",
     '2026-11-13T10:28:00Z', PASS,
     gold('out', 184200, 'card', 'DMART AVENUE', '5520', '631700000123', '2026-11-13', 'purchase', 'groceries')),
    ('sbicard-reward-offer', 'held_out', 'SBI Card <offers@sbicard.com>', '10X reward points this festive season',
     "Dear Cardholder,\n\nGet 10X reward points on spends above Rs. 5,000 at partner stores. Offer valid till 30 Nov 2026.",
     '2026-11-14T09:00:00Z', PASS, NOT_ALERT),
    # --- held out: Axis ------------------------------------------------------------------
    ('axis-cc-card', 'held_out', 'Axis Bank Alerts <alerts@axisbank.com>', 'Transaction alert on Axis Bank Credit Card no. XX8818',
     "Transaction alert on your Axis Bank Credit Card\n\nTransaction Amount\nINR 5830\nMerchant Name\nMAKEMYTRIP\n"
     "Axis Bank Credit Card No.\nXX8818\nDate & Time\n04-11-2026, 14:31:00 IST\nAvailable Limit\nINR 44170\n"
     "Total Credit Limit\nINR 50000", '2026-11-04T09:01:00Z', PASS,
     gold('out', 583000, 'card', 'MAKEMYTRIP', '8818', None, '2026-11-04', 'purchase', 'travel')),
    ('axis-cc-reversal', 'held_out', 'Axis Bank Alerts <alerts@axis.bank.in>', 'INR 640 txn. reversed at UBER',
     "Transaction reversed on your Axis Bank Credit Card\n\nTransaction Amount\nINR 640\nMerchant Name\nUBER\n"
     "Axis Bank Credit Card No.\nXX8818\nDate & Time\n06-11-26, 19:38:34 IST\nTransaction Status\nREVERSED",
     '2026-11-06T14:08:34Z', PASS,
     gold('in', 64000, 'card', 'UBER', '8818', None, '2026-11-06', 'refund')),
    ('axis-upi-debit', 'held_out', 'Axis Bank Alerts <alerts@axisbank.com>', 'Debit transaction alert for A/c no. XX2013',
     "Dear Customer,\n\nAmount Debited: INR 560.00\nAccount Number: XX2013\nDate & Time: 15-11-26, 10:04:11 IST\n"
     "Transaction Info: UPI/P2M/631812345678/BLINKIT\n\nAlways open to help you.\nAxis Bank Ltd",
     '2026-11-15T04:34:11Z', PASS,
     gold('out', 56000, 'upi', 'BLINKIT', '2013', '631812345678', '2026-11-15', 'purchase', 'groceries')),
    ('axis-neft-credit', 'held_out', 'Axis Bank Alerts <alerts@axisbank.com>', 'Credit transaction alert for A/c no. XX9702',
     "Dear Customer,\n\nINR 1,09,005.00 credited to A/c no. XX9702 on 16-11-26 at 11:20:05 IST. "
     "Info: NEFT/AXOIC1234567/NORTHWIND TRADERS PVT LTD. Available balance: INR 1,52,330.10.",
     '2026-11-16T05:50:05Z', PASS,
     gold('in', 10900500, 'neft', 'NORTHWIND TRADERS PVT LTD', '9702', 'AXOIC1234567', '2026-11-16', 'credit')),
    ('axis-declined', 'held_out', 'Axis Bank Alerts <alerts@axisbank.com>', 'Transaction declined on your Axis Bank Debit Card',
     "Dear Customer,\n\nYour transaction of INR 2,500.00 at CROMA on your Axis Bank Debit Card XX4410 was declined due to "
     "incorrect PIN.", '2026-11-17T12:00:00Z', PASS,
     gold('declined', 250000, 'card', 'CROMA', '4410', None, None, None)),
    # --- held out: banks with no tuning case at all -----------------------------------
    ('yes-upi', 'held_out', 'YES BANK <alerts@yes.bank.in>', 'Debit alert on your YES BANK account',
     "Dear Customer,\n\nINR 720.00 has been debited from your YES BANK account XXXXXXXX3388 on 17-11-2026 for UPI txn to "
     "SWIGGY (swiggy@ybl). UPI Ref No 632011122233.", '2026-11-17T14:00:00Z', PASS,
     gold('out', 72000, 'upi', 'SWIGGY', '3388', '632011122233', '2026-11-17', 'purchase', 'food_delivery')),
    ('idfc-upi', 'held_out', 'IDFC FIRST Bank <transaction.alerts@idfcfirstbank.com>', 'Your account has been debited',
     "Dear Customer,\n\nYour IDFC FIRST Bank account XX7781 has been debited for INR 1,099.00 on 18 Nov 2026 towards UPI payment "
     "to BHARTI AIRTEL LTD. RRN: 632100044455.", '2026-11-18T06:00:00Z', PASS,
     gold('out', 109900, 'upi', 'BHARTI AIRTEL LTD', '7781', '632100044455', '2026-11-18', 'purchase', 'phone_internet')),
    ('lookalike-sender', 'held_out', 'HDFC Bank Alerts <alerts@hdfc-bank-secure.com>', 'You have done a UPI txn. Check details!',
     hdfc_upi('4999.00', '********kyc@ybl', 'KYC UPDATE CELL', '18-11-26', '632199999999'),
     '2026-11-18T08:00:00Z', PASS, NOT_ALERT),
]


def build():
    emails = [{'id': case_id, 'split': split, 'sender': sender, 'subject': subject, 'body': body, 'received': received,
               'auth': auth, 'gold': expected} for case_id, split, sender, subject, body, received, auth, expected in CASES]
    ids = [item['id'] for item in emails]
    assert len(ids) == len(set(ids)), 'duplicate case id'
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'emails.json').write_text(json.dumps(emails, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    splits = {split: sum(1 for item in emails if item['split'] == split) for split in ('tuning', 'held_out')}
    (OUT / 'provenance.json').write_text(json.dumps({
        'name': 'MailMind synthetic bank-alert benchmark', 'license': 'CC0-1.0',
        'generator': 'scripts/build_bank_alerts_benchmark.py', 'cases': len(emails), 'splits': splits,
        'frozen': '2026-11-23, before the bank-alert reader was written',
        'notes': ('Synthetic Indian bank alert emails. Every name, account ending, payment address and reference is '
                  'invented. The HDFC UPI layout follows real alerts shared by the owner (structure only); the other '
                  'wordings follow public descriptions in akhilnarang/bank-email-parser (MIT), rewritten with new values. '
                  'Bank helpline numbers in footers are the banks\' published numbers.'),
    }, indent=1) + '\n', encoding='utf-8')
    (OUT / 'LICENSE.txt').write_text(
        'The synthetic bank-alert benchmark in this folder is dedicated to the public domain under CC0 1.0:\n'
        'https://creativecommons.org/publicdomain/zero/1.0/\n', encoding='utf-8')
    return emails


if __name__ == '__main__':
    print(len(build()), 'cases written')
