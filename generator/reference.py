"""Reference data, volumes and seeded defects for the synthetic trustee data.

Everything the generator plants on purpose is declared here once, with its
count, so the data-quality notebooks and the evals can be checked against a
truth file instead of against what the pipeline happens to find.

All data is synthetic. Office names are Queensland cities, not real QPT
offices, volumes or processes.
"""

SEED = 20261213

# Reporting window: three financial years, 01/07/2023 - 30/06/2026.
WINDOW_START = (2023, 7, 1)
WINDOW_END = (2026, 6, 30)
AS_AT = (2026, 6, 30)  # snapshot date for balances and "open" status

# Volumes (scale=1). The generator multiplies by --scale.
N_CLIENTS = 24_000
N_OFFICERS = 140
MAX_MONTHLY_TXNS_PER_FA_MATTER = 6

OFFICES = [
    # code, name, region, weight (share of clients, out of 100)
    ("BNE", "Brisbane", "South East", 34),
    ("IPS", "Ipswich", "South East", 9),
    ("GCT", "Gold Coast", "South East", 12),
    ("SSC", "Sunshine Coast", "South East", 9),
    ("TWB", "Toowoomba", "South West", 7),
    ("BDB", "Bundaberg", "Central", 5),
    ("ROK", "Rockhampton", "Central", 6),
    ("MKY", "Mackay", "Central", 5),
    ("TSV", "Townsville", "North", 8),
    ("CNS", "Cairns", "Far North", 5),
]

# Office effects, so the data has something to find (percent of the base):
# (estate step duration, complaint rate). Unlisted offices are (100, 100).
# Assumption for the demo only; says nothing about any real office.
OFFICE_EFFECTS = {
    "TSV": (140, 150),
    "CNS": (130, 135),
    "ROK": (115, 110),
    "GCT": (95, 125),
    "SSC": (90, 85),
    "IPS": (105, 95),
}
# Deceased estates draw more complaints than other matters (percent).
COMPLAINT_EST_PCT = 170

# Matter types and their share of matters (out of 100).
MATTER_TYPES = [
    ("FA", "Financial administration", 34),
    ("EST", "Deceased estate", 30),
    ("TRU", "Trust", 8),
    ("EPA", "Enduring power of attorney held", 10),
    ("WIL", "Will held in safe custody", 18),
]

# Deceased-estate milestones in order, with min/max days after the previous one.
ESTATE_MILESTONES = [
    ("REFERRAL", 0, 0),
    ("DEATH_CERT_RECEIVED", 3, 45),
    ("ASSETS_IDENTIFIED", 10, 90),
    ("GRANT_APPLIED", 7, 120),
    ("GRANT_ISSUED", 20, 150),
    ("ASSETS_COLLECTED", 15, 200),
    ("LIABILITIES_PAID", 10, 120),
    ("DISTRIBUTION", 7, 90),
    ("CLOSED", 1, 30),
]

# Financial administration: monthly money in and out, in cents (min, max).
FA_INCOME = [
    ("Age pension", 180_000, 210_000),
    ("Disability support pension", 170_000, 200_000),
    ("Rental income", 120_000, 260_000),
    ("Interest", 500, 9_000),
]
FA_OUTGOINGS = [
    ("Aged care fees", 160_000, 330_000),
    ("Accommodation and rent", 90_000, 220_000),
    ("Utilities", 8_000, 45_000),
    ("Personal allowance", 10_000, 60_000),
    ("Medical and pharmacy", 2_000, 40_000),
    ("Insurance", 5_000, 30_000),
    ("Administration fee", 3_000, 18_000),
]

COMPLAINT_CATEGORIES = [
    ("TIMELINESS", "Timeliness of payment or action", 34),
    ("COMMS", "Communication and responsiveness", 26),
    ("FEES", "Fees and charges", 14),
    ("DECISION", "Disagreement with a decision", 16),
    ("PRIVACY", "Privacy or information handling", 4),
    ("STAFF", "Staff conduct", 6),
]
COMPLAINT_CHANNELS = [("Phone", 40), ("Email", 30), ("Web form", 20), ("Letter", 6), ("In person", 4)]
COMPLAINT_RATE_PER_1000_MATTERS = 45

# Seeded data-quality defects: (code, description, count at scale=1).
# The data-quality notebook must find exactly these; the truth file lists ids.
DEFECTS = [
    ("DUP_CLIENT", "Same person entered twice: name case/spacing variant, same date of birth", 180),
    ("MISSING_DOB", "Client with no date of birth", 240),
    ("BAD_POSTCODE", "Postcode outside Queensland ranges (4000-4999, 9000-9999)", 90),
    ("TXN_AFTER_DEATH", "Financial administration transaction dated after the client's date of death", 60),
    ("UNKNOWN_OFFICER", "Matter assigned to an officer id not in the officer list", 45),
    ("FUTURE_EVENT", "Estate milestone dated after the as-at date", 30),
    ("CLOSED_BEFORE_OPENED", "Matter closed date earlier than opened date", 25),
]

# Sensitive columns: classified OFFICIAL:Sensitive, kept out of gold and of
# anything an AI component can see. The classification register is built from this.
SENSITIVE_COLUMNS = {
    "clients": ["given_name", "family_name", "date_of_birth", "phone", "email", "street_address"],
}

GIVEN_NAMES = [
    "Margaret", "Robert", "Patricia", "John", "Barbara", "William", "Helen", "Kevin", "Dorothy", "Peter",
    "Joan", "Graham", "Shirley", "Ian", "Betty", "Brian", "Valerie", "Colin", "Jean", "Raymond",
    "Aroha", "Mei", "Nguyen", "Priya", "Ahmed", "Sione", "Lucia", "Tamati", "Wei", "Fatima",
    "Jessica", "Daniel", "Sarah", "Michael", "Emma", "Liam", "Chloe", "Noah", "Olivia", "Jack",
]
FAMILY_NAMES = [
    "Smith", "Jones", "Williams", "Brown", "Wilson", "Taylor", "Johnson", "White", "Martin", "Anderson",
    "Thompson", "Nguyen", "Thomas", "Walker", "Harris", "Lee", "Ryan", "Robinson", "Kelly", "King",
    "Chen", "Wang", "Singh", "Patel", "Murphy", "O'Brien", "Campbell", "Mitchell", "Young", "Clarke",
    "Fa'amausili", "Kaur", "Tran", "Li", "Hughes", "Edwards", "Morris", "Cooper", "Ward", "Baker",
]
# Real Queensland postcodes by office (synthetic people, real places).
POSTCODES = {
    "BNE": [4000, 4005, 4051, 4064, 4101, 4120, 4151, 4169, 4122, 4012],
    "IPS": [4305, 4300, 4301, 4304, 4306],
    "GCT": [4215, 4217, 4218, 4220, 4211],
    "SSC": [4551, 4556, 4558, 4560, 4572],
    "TWB": [4350, 4352, 4355, 4370, 4390],
    "BDB": [4670, 4655, 4660],
    "ROK": [4700, 4701, 4703, 4720],
    "MKY": [4740, 4741, 4750],
    "TSV": [4810, 4812, 4814, 4815, 4817],
    "CNS": [4870, 4868, 4878, 4880, 4895],
}
