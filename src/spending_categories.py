"""What each payment was spent on, decided on this computer.

Every payment gets one category with the reason it was chosen:

1. your choice for that merchant (applies to every past and future payment
   from it, and can be undone);
2. its kind: an investment, a transfer between your own accounts or a
   credit-card bill payment is never spending, whatever the merchant;
3. for a payment from a bank alert or a wallet load: a wallet top-up
   (Amazon Pay balance, Paytm wallet ...), or a payment to a person (a name
   with no company words, paid by UPI or bank transfer);
4. a built-in directory of common Indian merchants ("Swiggy" is food
   delivery, "Indian Oil" is fuel), matched as whole words on the merchant
   name, most specific first ("Swiggy Instamart" is groceries, not food
   delivery);
5. otherwise "Not categorised yet": shown with its total, never hidden in
   Miscellaneous. Miscellaneous holds only what you put there.

No provider is asked, and no amount is involved: the category comes from
the merchant name and the payment's kind alone. Alcohol is counted under
Food and dining.
"""
import re

# (key, label, group). The order is the order shown.
CATEGORIES = (
    ('food_dining', 'Food and dining', 'Everyday'),
    ('food_delivery', 'Food delivery', 'Everyday'),
    ('groceries', 'Groceries', 'Everyday'),
    ('fuel', 'Fuel', 'Everyday'),
    ('rent', 'Rent', 'Home'),
    ('electricity_water', 'Electricity and water', 'Home'),
    ('gas', 'Gas', 'Home'),
    ('phone_internet', 'Phone and internet', 'Home'),
    ('household', 'Household and maintenance', 'Home'),
    ('cabs', 'Cabs and auto', 'Moving around'),
    ('public_transport', 'Public transport', 'Moving around'),
    ('travel', 'Travel (flights, trains, hotels)', 'Moving around'),
    ('vehicle', 'Vehicle (service, parking, tolls)', 'Moving around'),
    ('shopping', 'Shopping (clothes, electronics)', 'Lifestyle'),
    ('wallet_topups', 'Wallet top-ups', 'Lifestyle'),
    ('entertainment', 'Entertainment and subscriptions', 'Lifestyle'),
    ('personal_care', 'Personal care', 'Lifestyle'),
    ('gifts_donations', 'Gifts and donations', 'Lifestyle'),
    ('medical', 'Medical and pharmacy', 'Health and learning'),
    ('fitness', 'Fitness', 'Health and learning'),
    ('education', 'Education', 'Health and learning'),
    ('emi_loans', 'EMIs and loans', 'Money commitments'),
    ('insurance', 'Insurance', 'Money commitments'),
    ('card_fees', 'Credit-card fees and interest', 'Money commitments'),
    ('taxes', 'Taxes', 'Money commitments'),
    ('investments', 'Investments', 'Not spending'),
    ('self_transfer', 'Transfers to yourself', 'Not spending'),
    ('card_payment', 'Credit-card bill payments', 'Not spending'),
    ('cash_withdrawal', 'Cash withdrawals', 'Not spending'),
    ('paid_to_person', 'Paid to people', 'Other'),
    ('miscellaneous', 'Miscellaneous', 'Other'),
    ('uncategorised', 'Not categorised yet', 'Other'),
)
LABELS = {key: label for key, label, _group in CATEGORIES}
KEYS = tuple(key for key, _label, _group in CATEGORIES)
CHOOSABLE = tuple(key for key in KEYS if key != 'uncategorised')
NOT_SPENDING = ('investments', 'self_transfer', 'card_payment', 'cash_withdrawal')

# Most specific first: the first rule whose words appear in the merchant name wins.
DIRECTORY = (
    ('groceries', ('swiggy instamart', 'instamart', 'zepto', 'blinkit', 'grofers', 'bigbasket', 'big basket', 'jiomart',
                   'dmart', 'avenue supermarts', 'reliance fresh', 'reliance smart', 'more supermarket', 'spencers',
                   'nature s basket', 'metro cash', 'star bazaar', 'amazon fresh', 'flipkart minutes', 'country delight',
                   'milkbasket', 'licious', 'freshtohome', 'supermarket', 'kirana', 'grocery', 'groceries')),
    ('food_delivery', ('swiggy', 'zomato', 'eatsure', 'faasos', 'box8', 'magicpin', 'eatclub')),
    ('food_dining', ('restaurant', 'cafe', 'coffee', 'starbucks', 'mcdonald', 'mcdonalds', 'kfc', 'burger king',
                     'pizza hut', 'dominos', 'domino s', 'subway', 'haldiram', 'haldirams', 'barbeque nation', 'chaayos',
                     'third wave', 'blue tokai', 'dunkin', 'wow momo', 'biryani', 'dhaba', 'bakery', 'sweets',
                     'food court', 'eatery', 'kitchen', 'bistro', 'canteen',
                     # alcohol is counted under Food and dining
                     'wines', 'wine shop', 'wine store', 'liquor', 'beer', 'brewery', 'brewing', 'pub', 'tavern',
                     'spirits', 'bar and', 'lounge bar', 'living liquidz', 'tonique', 'beverages corporation')),
    ('fuel', ('indian oil', 'iocl', 'indianoil', 'hpcl', 'hindustan petroleum', 'bharat petroleum', 'bpcl', 'shell india',
              'shell petrol', 'nayara', 'jio bp', 'jio-bp', 'reliance petroleum', 'essar oil', 'petrol', 'petroleum',
              'fuel station', 'fuels', 'filling station', 'service station', 'cng station', 'ev charging')),
    ('cabs', ('uber', 'ola', 'ola cabs', 'olacabs', 'quick ride', 'indrive', 'ani technologies', 'rapido', 'blusmart', 'meru', 'namma yatri', 'bluesmart')),
    ('public_transport', ('metro rail', 'mumbai metro', 'metro one', 'delhi metro', 'pune metro', 'kochi metro',
                          'nagpur metro', 'kolkata metro', 'ahmedabad metro', 'lucknow metro', 'dmrc', 'bmrcl', 'mmrcl', 'mmrc', 'chennai metro', 'hyderabad metro', 'namma metro',
                          'bmtc', 'best undertaking', 'ksrtc', 'msrtc', 'tsrtc', 'apsrtc', 'gsrtc', 'upsrtc')),
    ('travel', ('irctc', 'makemytrip', 'make my trip', 'goibibo', 'cleartrip', 'yatra', 'ixigo', 'easemytrip', 'indigo',
                'interglobe', 'air india', 'akasa', 'spicejet', 'vistara', 'oyo', 'airbnb', 'booking com', 'agoda',
                'redbus', 'abhibus', 'trivago', 'taj hotels', 'marriott', 'hyatt', 'itc hotels', 'treebo', 'fabhotels',
                'zostel', 'hotel', 'hotels', 'resort', 'airlines', 'airways')),
    ('vehicle', ('apollo tyres', 'mrf tyres', 'ceat', 'fastag', 'parking', 'toll plaza', 'toll', 'car service', 'bike service', 'tyres', 'tyre', 'car wash',
                 'maruti suzuki service', 'hero motocorp', 'bajaj auto', 'honda service')),
    ('rent', ('rent', 'nobroker', 'housing com', 'nestaway', 'stanza living', 'zolo', 'colive')),
    ('electricity_water', ('electricity', 'bescom', 'msedcl', 'mahadiscom', 'tata power', 'adani electricity', 'bses',
                           'tneb', 'tangedco', 'torrent power', 'cesc', 'kseb', 'pspcl', 'uppcl', 'tsspdcl',
                           'apspdcl', 'water board', 'jal board', 'water supply', 'bwssb')),
    ('gas', ('indane', 'hp gas', 'bharatgas', 'bharat gas', 'mahanagar gas', 'igl', 'indraprastha gas', 'adani gas',
             'adani total gas', 'gujarat gas', 'piped gas', 'lpg')),
    ('phone_internet', ('airtel', 'bharti airtel', 'jio', 'reliance jio', 'vodafone', 'vodafone idea', 'bsnl', 'mtnl',
                        'act fibernet', 'hathway', 'tata play', 'tata sky', 'dish tv', 'excitel', 'spectra', 'broadband',
                        'fibernet', 'recharge')),
    ('household', ('urban company', 'urbanclap', 'pepperfry', 'ikea', 'home centre', 'housejoy', 'livspace',
                   'wakefit', 'sleepyhead', 'hardware', 'plumber', 'electrician', 'laundry', 'dry clean')),
    ('medical', ('pharmacy', 'pharma', 'chemist', 'medical store', 'apollo', 'medplus', 'netmeds', '1mg', 'tata 1mg',
                 'pharmeasy', 'hospital', 'clinic', 'diagnostic', 'diagnostics', 'pathology', 'practo', 'dr lal',
                 'thyrocare', 'max healthcare', 'fortis', 'manipal', 'narayana', 'dental', 'healthcare')),
    ('fitness', ('cult fit', 'cultfit', 'curefit', 'gym', 'fitness', 'golds gym', 'gold s gym', 'anytime fitness',
                 'healthifyme', 'yoga')),
    ('education', ('school', 'college', 'university', 'coursera', 'udemy', 'byjus', 'byju s', 'unacademy', 'upgrad',
                   'simplilearn', 'great learning', 'tuition', 'exam fee', 'examination', 'academy', 'institute',
                   'vedantu', 'physicswallah', 'physics wallah', 'scaler',
                   # fees, admissions and exams
                   'school fee', 'school fees', 'college fee', 'tuition fee', 'admission', 'admission fee', 'exam',
                   'nta', 'upsc', 'ssc', 'ibps', 'cbse', 'icse', 'neet', 'jee', 'gate exam', 'cat exam',
                   'pearson vue', 'prometric', 'ets', 'toefl', 'gre', 'gmat', 'ielts', 'british council', 'idp education',
                   # coaching and test prep
                   'coaching', 'classes', 'allen career', 'allen kota', 'aakash', 'fiitjee', 'resonance', 'testbook', 'adda247', 'classplus',
                   'made easy', 'career launcher', 'time education', 'ims learning',
                   # online learning
                   'edx', 'skillshare', 'masterclass', 'linkedin learning', 'khan academy', 'duolingo', 'brilliant org',
                   'coding ninjas', 'geeksforgeeks', 'leetcode', 'educative', 'pluralsight', 'datacamp', 'nptel',
                   'swayam', 'internshala trainings',
                   # books and study material
                   'bookstore', 'book store', 'book house', 'book depot', 'books', 'crossword', 'sapna book',
                   'scholastic', 'oswaal', 'arihant', 'stationery', 'library')),
    ('insurance', ('insurance', 'policybazaar', 'acko', 'go digit', 'hdfc ergo', 'icici lombard', 'star health',
                   'max life', 'tata aia', 'bajaj allianz', 'sbi life', 'lic', 'lic of india', 'life insurance corporation',
                   'care health', 'niva bupa', 'aditya birla health')),
    ('emi_loans', ('emi', 'loan', 'bajaj finserv', 'bajaj finance', 'home credit', 'kreditbee', 'moneyview', 'navi loan',
                   'lazypay', 'simpl', 'zestmoney', 'cashe', 'fibe', 'early salary')),
    ('card_fees', ('annual fee', 'joining fee', 'late payment fee', 'finance charges', 'interest charged',
                   'overlimit fee', 'card fee')),
    ('taxes', ('income tax', 'incometax', 'tds', 'gst payment', 'property tax', 'challan', 'tax payment', 'municipal')),
    ('cash_withdrawal', ('atm', 'cash withdrawal', 'atm withdrawal')),
    ('personal_care', ('nykaa', 'purplle', 'mamaearth', 'salon', 'lakme', 'naturals salon', 'enrich', 'barber',
                       'beauty', 'cosmetics')),
    ('gifts_donations', ('donation', 'charity', 'give india', 'giveindia', 'ketto', 'milaap', 'temple', 'gurudwara',
                         'ferns n petals', 'fnp', 'igp', 'archies')),
    ('entertainment', ('netflix', 'prime video', 'amazon prime', 'hotstar', 'disney', 'jiocinema', 'jiohotstar',
                       'sonyliv', 'zee5', 'spotify', 'youtube', 'gaana', 'jiosaavn', 'apple music', 'apple tv',
                       'bookmyshow', 'pvr', 'inox', 'cinepolis', 'steam', 'playstation', 'xbox',
                       'audible', 'kindle', 'google play', 'google one', 'icloud', 'dropbox', 'microsoft',
                       'openai', 'chatgpt', 'anthropic', 'claude', 'perplexity', 'canva', 'notion', 'adobe', 'aws',
                       'amazon web services', 'github', 'figma', 'linkedin', 'zoom', 'google', 'apple services')),
    ('shopping', ('amazon', 'flipkart', 'myntra', 'ajio', 'meesho', 'tata cliq', 'croma', 'reliance digital', 'vijay sales',
                  'decathlon', 'lifestyle stores', 'westside', 'shoppers stop', 'h m', 'zara', 'uniqlo', 'pantaloons',
                  'max fashion', 'lenskart', 'firstcry', 'snapdeal', 'boat lifestyle', 'apple store', 'samsung',
                  'oneplus', 'xiaomi', 'bata', 'nike', 'adidas', 'puma', 'tanishq', 'caratlane', 'electronics',
                  'fashion', 'footwear', 'garments')),
)
_COMPILED = tuple((category, tuple((word, re.compile(r'(?<![a-z0-9])' + re.escape(word) + r'(?![a-z0-9])'))
                                   for word in words)) for category, words in DIRECTORY)
# What a ticket, ride or booking is for decides its category, whichever app
# or operator sold it (a booking app, a cab app, a payments app, the operator
# itself). Each rule needs a "what" word and a "ticket" word on the same line.
_LOCAL = (r'metro(?!\s*(?:cash|shoes|brands?|mall|store))|monorail|(?:city|local|bmtc|best) bus(?:es)?|local trains?|'
          r'suburban(?: trains?)?|uts')
_LOCAL_TICKET = r'tickets?|bookings?|pass(?:es)?|journeys?|trips?|recharged?|cards?|qr|fares?|rides?'
_CAB = (r'cabs?|taxis?|auto[- ]?rickshaws?|auto rides?|bike[- ]?taxis?|rides?|uber (?:go|moto|auto|premier|xl)|'
        r'ola (?:mini|prime|auto|bike)|rapido (?:bike|auto|cab)')
_CAB_TICKET = r'receipts?|fares?|trips?|bookings?|booked|invoices?|total|completed|summary'
_TRAIN_FLIGHT_HOTEL = (r'trains?|railways?|irctc|flights?|airlines?|airways|air tickets?|boarding pass(?:es)?|'
                       r'hotels?|resorts?|homestays?|hostels?|room nights?|check-?in|bus tickets?|bus bookings?|'
                       r'sleeper|seater|volvo|pnr')
_TRAVEL_TICKET = (r'tickets?|bookings?|booked|reservations?|confirm(?:ed|ation)|itinerary|invoices?|fares?|'
                  r'pnr|stay|nights?|passengers?|travell?ers?|guests?')


def _near(first, second):
    """A `first` word and a `second` word on the same line, in either order."""
    a, b = f'(?:{first})', f'(?:{second})'
    return re.compile(rf'(?i)\b{a}\b[^\n]{{0,60}}?\b{b}\b|\b{b}\b[^\n]{{0,60}}?\b{a}\b')


# The most local kind first: a metro ticket bought in a cab app is public
# transport, and a cab booked in a travel app is a cab.
_TRIPS = (
    ('public_transport', (_near(_LOCAL, _LOCAL_TICKET),),
     'A metro, local train or city bus ticket, pass or card recharge.'),
    ('cabs', (_near(_CAB, _CAB_TICKET), re.compile(r'(?i)\bthanks for riding\b|\byour (?:ride|trip) with\b')),
     'A cab, auto or bike-taxi ride.'),
    ('travel', (_near(_TRAIN_FLIGHT_HOTEL, _TRAVEL_TICKET), re.compile(r'(?i)\bpnr\b|\bboarding pass\b|\bcheck-?in date\b')),
     'A train, flight, hotel or long-distance bus booking.'),
)


# Sellers whose tickets take their category from the trip.
_SELLS_TRIPS = frozenset({'public_transport', 'cabs', 'travel', 'shopping'})


def trip_category(entry):
    """(category, reason) for a ticket or booking, from what it is for, or None."""
    text = f"{entry.get('subject') or ''}\n{entry.get('evidence') or ''}\n{(entry.get('body') or '')[:2000]}"
    for category, patterns, reason in _TRIPS:
        if any(pattern.search(text) for pattern in patterns):
            return category, reason
    return None


_CARD_BILL = re.compile(r'(?i)\b(?:credit card (?:bill|payment)|card bill|payment (?:received )?towards your (?:\w+ )?credit card|'
                        r'payment\b[^\n]{0,60}?\b(?:on|towards|for) your\b[^\n]{0,30}?\bcredit card)\b')


def _key(text):
    return re.sub(r'[^a-z0-9]+', ' ', (text or '').casefold()).strip()


def categorise(entry, choices=None):
    """(category, reason, source) for one book entry. `choices` maps a
    merchant key to the category you chose for it."""
    choices = choices or {}
    merchant_key = entry.get('merchant_key') or _key(entry.get('merchant_display') or entry.get('merchant'))
    if entry.get('reason') == 'card_statement':
        # A card statement is a card bill whatever its sender was put in.
        return 'card_payment', 'A credit-card statement: its purchases are counted one by one.', 'kind'
    if merchant_key in choices:
        category = choices[merchant_key]
        return category, f'You put every payment from {entry.get("merchant_display") or entry.get("merchant")} in {LABELS[category]}.', 'you'
    kind = entry.get('kind')
    if kind == 'investment' or entry.get('reason') == 'investment':
        return 'investments', 'An investment: money still yours, not spending.', 'kind'
    if kind == 'transfer' or entry.get('reason') == 'transfer':
        text = re.sub(r'\s+', ' ', f"{entry.get('evidence') or ''} {entry.get('subject') or ''} "
                                     f"{(entry.get('body') or '')[:1500]}")
        if _CARD_BILL.search(text):
            return 'card_payment', 'Paying a credit-card bill: the card spending itself is what counts.', 'kind'
        return 'self_transfer', 'Money moved between your own accounts.', 'kind'
    from .payee_rules import is_wallet_topup, looks_like_person
    if is_wallet_topup(entry.get('merchant_display') or entry.get('merchant'), entry.get('payee_address')):
        return 'wallet_topups', 'Money loaded into a wallet (counted when loaded; what you buy from it may be counted too).', 'wallet'
    name = f' {merchant_key} '
    known = next(((category, word) for category, words in _COMPILED for word, pattern in words
                  if pattern.search(name)), None)
    # A ticket, ride or booking: what it is for decides, when the seller sells
    # trips or a bit of everything (a booking, cab, payments or shopping app,
    # or a seller with no rule). A seller that is clearly something else (a
    # course, a cinema, a restaurant) keeps its category: "booking hotels" in a
    # course title is not a stay.
    if known is None or known[0] in _SELLS_TRIPS:
        trip = trip_category(entry)
        if trip:
            return trip[0], trip[1], 'directory'
    if known:
        return known[0], f'The merchant name contains "{known[1]}".', 'directory'
    # Only money you paid out goes to Paid to people (money received is never spending).
    if entry.get('bank') and entry.get('kind') not in ('credit', 'refund') and entry.get('method') in ('upi', 'neft', 'imps', 'rtgs') and looks_like_person(
            entry.get('merchant_display') or entry.get('merchant')):
        return 'paid_to_person', 'Paid to a person (a name with no company words). Change it once if it is a business.', 'person'
    return 'uncategorised', 'No rule matches this merchant yet. Choose a category to apply it to every payment from it.', 'none'


def by_category(entries, currency):
    """Counted payments of one currency, per category: spent, refunded and
    net. The categories' spent amounts add up exactly to the month's spent."""
    found = {}
    for entry in entries:
        if entry['currency'] != currency or entry['status'] != 'counted':
            continue
        bucket = found.setdefault(entry['category'], {'category': entry['category'], 'label': LABELS[entry['category']],
                                                      'spent_minor': 0, 'refunds_minor': 0, 'count': 0})
        bucket['count'] += 1
        bucket['spent_minor' if entry['reason'] == 'spent' else 'refunds_minor'] += entry['amount_minor']
    for bucket in found.values():
        bucket['net_minor'] = bucket['spent_minor'] - bucket['refunds_minor']
    order = {key: index for index, key in enumerate(KEYS)}
    return sorted(found.values(), key=lambda item: (-item['net_minor'], order[item['category']]))
