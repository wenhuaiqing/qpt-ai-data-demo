"""Generate the synthetic trustee data: source-system extracts as CSV.

Deterministic: one seeded integer RNG, integer money (cents), dates as
ordinals, so the output is byte-identical on macOS and Linux. Seeded defects
come from reference.DEFECTS; their ids go to a truth file outside the landing
folder, which the Fabric pipeline never reads.

    uv run python generator/generate.py --out data --scale-pct 100
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from datetime import date
from pathlib import Path

import reference as ref

D = date.toordinal
WIN_START = D(date(*ref.WINDOW_START))
WIN_END = D(date(*ref.WINDOW_END))
AS_AT = D(date(*ref.AS_AT))
# ACMA's reserved fictional mobile numbers, so no real phone is ever generated.
FICTIONAL_MOBILES = ["0491 570 006", "0491 570 156", "0491 570 157", "0491 570 158",
                     "0491 570 159", "0491 570 110", "0491 570 313", "0491 570 737",
                     "0491 571 266", "0491 571 491", "0491 572 549", "0491 572 665"]
STREETS = ["Main", "Church", "Station", "Queen", "George", "Mary", "Victoria", "Albert",
           "Railway", "Park", "Hill", "River", "Beach", "Bay", "Ocean", "Wattle"]


def iso(o: int | None) -> str:
    return "" if o is None else date.fromordinal(o).isoformat()


class Gen:
    def __init__(self, scale_pct: int):
        self.r = random.Random(ref.SEED)
        self.scale_pct = scale_pct
        self.clients: list[dict] = []
        self.matters: list[dict] = []
        self.events: list[dict] = []
        self.txns: list[dict] = []
        self.complaints: list[dict] = []
        self.officers: list[dict] = []
        self.truth: dict[str, list[str]] = {}

    # --- helpers (integer-only decisions) ---
    def n(self, base: int) -> int:
        return max(1, base * self.scale_pct // 100)

    def pick_w(self, items, w_index=-1):
        total = sum(i[w_index] for i in items)
        x = self.r.randrange(total)
        for it in items:
            x -= it[w_index]
            if x < 0:
                return it
        raise AssertionError

    def between(self, lo: int, hi: int) -> int:
        return lo + self.r.randrange(hi - lo + 1)

    def money(self, lo: int, hi: int) -> int:
        return self.between(lo, hi)

    # --- build ---
    def build(self):
        self.make_officers()
        self.make_clients_and_matters()
        self.make_fa_transactions()
        self.make_estates()
        self.make_complaints()
        self.plant_defects()

    def make_officers(self):
        i = 0
        for code, _name, _region, weight in ref.OFFICES:
            for _ in range(max(2, ref.N_OFFICERS * weight // 100)):
                i += 1
                role = ["Client officer", "Estate officer", "Trust officer"][self.r.randrange(3)]
                self.officers.append({"officer_id": f"O{i:03d}", "office_code": code, "role": role,
                                      "fte_tenths": str(self.between(6, 10))})
        self.officers_by_office = {}
        for o in self.officers:
            self.officers_by_office.setdefault(o["office_code"], []).append(o["officer_id"])

    def new_client(self, office: str, dob: int, dod: int | None) -> dict:
        cid = f"C{len(self.clients) + 1:06d}"
        g = ref.GIVEN_NAMES[self.r.randrange(len(ref.GIVEN_NAMES))]
        f = ref.FAMILY_NAMES[self.r.randrange(len(ref.FAMILY_NAMES))]
        pc = ref.POSTCODES[office][self.r.randrange(len(ref.POSTCODES[office]))]
        c = {
            "client_id": cid, "given_name": g, "family_name": f, "date_of_birth": iso(dob),
            "date_of_death": iso(dod), "gender": "X" if self.r.randrange(100) < 2 else "FM"[self.r.randrange(2)],
            "street_address": f"{self.between(1, 240)} {STREETS[self.r.randrange(len(STREETS))]} Street",
            "postcode": str(pc), "office_code": office,
            "phone": FICTIONAL_MOBILES[self.r.randrange(len(FICTIONAL_MOBILES))],
            "email": f"{g.lower()}.{f.lower().replace(chr(39), '')}{self.between(1, 99)}@example.com",
            "created_date": "",
        }
        self.clients.append(c)
        return c

    def new_matter(self, client: dict, mtype: str, opened: int, closed: int | None) -> dict:
        office = client["office_code"]
        offs = self.officers_by_office[office]
        if closed is not None and closed > AS_AT:
            closed = None
        m = {
            "matter_id": f"M{len(self.matters) + 1:07d}", "client_id": client["client_id"],
            "matter_type": mtype, "office_code": office, "officer_id": offs[self.r.randrange(len(offs))],
            "opened_date": iso(opened), "closed_date": iso(closed),
            "status": "Closed" if closed is not None and closed <= AS_AT else "Open",
        }
        self.matters.append(m)
        return m

    def make_clients_and_matters(self):
        self.fa_matters: list[tuple[dict, dict, int, int | None]] = []
        self.estates: list[tuple[dict, dict]] = []
        for _ in range(self.n(ref.N_CLIENTS)):
            office = self.pick_w(ref.OFFICES)[0]
            mtype = self.pick_w(ref.MATTER_TYPES)[0]
            if mtype == "EST":
                dob = D(date(1925, 1, 1)) + self.r.randrange(365 * 70)
                dod = self.between(WIN_START - 30, AS_AT - 60)
                c = self.new_client(office, dob, dod)
                self.open_estate(c, dod)
                continue
            if mtype in ("FA", "EPA"):
                dob = D(date(1930, 1, 1)) + self.r.randrange(365 * 70)
            else:
                dob = D(date(1940, 1, 1)) + self.r.randrange(365 * 60)
            opened = self.between(D(date(2008, 7, 1)), WIN_END - 30)
            # FA and will clients sometimes die in the window; FA closes, an estate opens.
            dies = mtype in ("FA", "WIL") and self.r.randrange(100) < (9 if mtype == "FA" else 6)
            dod = self.between(max(opened + 60, WIN_START), AS_AT - 60) if dies and opened + 60 < AS_AT - 60 else None
            c = self.new_client(office, dob, dod)
            c["created_date"] = iso(opened - self.between(0, 20))
            closed = None
            if mtype == "WIL" and dod is not None:
                closed = dod + self.between(1, 30)  # will released to the estate
            if mtype == "FA":
                if dod is not None:
                    closed = dod + self.between(5, 40)
                elif self.r.randrange(100) < 12 and opened + 90 < WIN_END:
                    closed = self.between(max(opened + 90, WIN_START), WIN_END)
            elif mtype == "TRU" and self.r.randrange(100) < 10 and opened + 365 < WIN_END:
                closed = self.between(max(opened + 365, WIN_START), WIN_END)
            m = self.new_matter(c, mtype, opened, closed)
            if mtype == "FA":
                self.fa_matters.append((c, m, opened, closed))
            if dod is not None:
                self.open_estate(c, dod)

    def open_estate(self, c: dict, dod: int):
        referral = dod + self.between(2, 60)
        if not c["created_date"]:
            c["created_date"] = iso(referral)
        m = self.new_matter(c, "EST", referral, None)
        self.estates.append((c, m))

    def make_fa_transactions(self):
        tid = 0
        for c, m, opened, closed in self.fa_matters:
            start = max(opened, WIN_START)
            end = min(closed if closed is not None else AS_AT, AS_AT)
            if c["date_of_death"]:
                end = min(end, D(date.fromisoformat(c["date_of_death"])))
            d0 = date.fromordinal(start)
            y, mo = d0.year, d0.month
            incomes = [ref.FA_INCOME[self.r.randrange(2)]] + ([ref.FA_INCOME[2]] if self.r.randrange(100) < 18 else [])
            while True:
                first = D(date(y, mo, 1))
                if first > end:
                    break
                lines = [(cat, lo, hi, "IN") for cat, lo, hi in incomes]
                if self.r.randrange(100) < 70:
                    lines.append((*ref.FA_INCOME[3], "IN"))
                k = self.between(2, ref.MAX_MONTHLY_TXNS_PER_FA_MATTER - len(lines) if ref.MAX_MONTHLY_TXNS_PER_FA_MATTER - len(lines) > 2 else 2)
                for cat, lo, hi in self.r.sample(ref.FA_OUTGOINGS, k):
                    lines.append((cat, lo, hi, "OUT"))
                for cat, lo, hi, direction in lines:
                    day = first + self.between(0, 27)
                    if day < start or day > end:
                        continue
                    tid += 1
                    amt = self.money(lo, hi)
                    self.txns.append({"txn_id": f"T{tid:08d}", "matter_id": m["matter_id"], "txn_date": iso(day),
                                      "category": cat, "direction": direction,
                                      "amount_cents": str(amt if direction == "IN" else -amt)})
                y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        self._tid = tid

    def make_estates(self):
        tid = self._tid
        for c, m in self.estates:
            day = D(date.fromisoformat(m["opened_date"]))
            # Gross estate: skewed, $5k - $2.5m.
            band = self.r.randrange(100)
            gross = self.money(500_000, 15_000_000) if band < 55 else self.money(15_000_000, 80_000_000) if band < 92 else self.money(80_000_000, 250_000_000)
            reached = []
            slow = ref.OFFICE_EFFECTS.get(m["office_code"], (100, 100))[0]
            for code, lo, hi in ref.ESTATE_MILESTONES:
                day = day + self.between(lo, hi) * slow // 100
                if day > AS_AT:
                    break
                reached.append((code, day))
            for code, d_ in reached:
                self.events.append({"matter_id": m["matter_id"], "event_type": code, "event_date": iso(d_)})
            codes = {c_: d_ for c_, d_ in reached}
            if "ASSETS_COLLECTED" in codes:
                parts = self.between(1, 4)
                for i in range(parts):
                    tid += 1
                    amt = gross // parts + (gross % parts if i == 0 else 0)
                    cat = ["Bank balances", "Property sale", "Shares and investments", "Superannuation"][i]
                    self.txns.append({"txn_id": f"T{tid:08d}", "matter_id": m["matter_id"],
                                      "txn_date": iso(codes["ASSETS_COLLECTED"] - self.between(0, 30)),
                                      "category": cat, "direction": "IN", "amount_cents": str(amt)})
            if "LIABILITIES_PAID" in codes:
                liab = gross * self.between(3, 25) // 100
                fee = gross * self.between(15, 35) // 1000  # synthetic administration rate, not QPT's schedule
                tid += 1
                self.txns.append({"txn_id": f"T{tid:08d}", "matter_id": m["matter_id"], "txn_date": iso(codes["LIABILITIES_PAID"]),
                                  "category": "Estate liabilities", "direction": "OUT", "amount_cents": str(-liab)})
                tid += 1
                self.txns.append({"txn_id": f"T{tid:08d}", "matter_id": m["matter_id"], "txn_date": iso(codes["LIABILITIES_PAID"]),
                                  "category": "Administration fee", "direction": "OUT", "amount_cents": str(-fee)})
                if "DISTRIBUTION" in codes:
                    rest = gross - liab - fee
                    ben = self.between(1, 4)
                    for i in range(ben):
                        tid += 1
                        amt = rest // ben + (rest % ben if i == 0 else 0)
                        self.txns.append({"txn_id": f"T{tid:08d}", "matter_id": m["matter_id"], "txn_date": iso(codes["DISTRIBUTION"]),
                                          "category": "Distribution to beneficiary", "direction": "OUT", "amount_cents": str(-amt)})
            if "CLOSED" in codes:
                m["closed_date"] = iso(codes["CLOSED"])
                m["status"] = "Closed"
        self._tid = tid

    def make_complaints(self):
        chosen = []
        for m in self.matters:
            pct = ref.OFFICE_EFFECTS.get(m["office_code"], (100, 100))[1]
            if m["matter_type"] == "EST":
                pct = pct * ref.COMPLAINT_EST_PCT // 100
            if self.r.randrange(1000 * 100) < ref.COMPLAINT_RATE_PER_1000_MATTERS * pct:
                chosen.append(m)
        for i, m in enumerate(chosen):
            lo = max(D(date.fromisoformat(m["opened_date"])), WIN_START)
            hi = min(D(date.fromisoformat(m["closed_date"])) if m["closed_date"] else AS_AT, AS_AT)
            if lo > hi:
                continue
            rec = self.between(lo, hi)
            resolved = rec + self.between(1, 75)
            cat = self.pick_w(ref.COMPLAINT_CATEGORIES)
            outcome = ["Upheld", "Partly upheld", "Not upheld", "Withdrawn"][self.pick_w([(0, 22), (1, 28), (2, 42), (3, 8)])[0]]
            self.complaints.append({
                "complaint_id": f"K{i + 1:06d}", "matter_id": m["matter_id"], "received_date": iso(rec),
                "channel": self.pick_w(ref.COMPLAINT_CHANNELS)[0], "category_code": cat[0],
                "resolved_date": iso(resolved) if resolved <= AS_AT else "",
                "outcome": outcome if resolved <= AS_AT else "",
            })

    # --- defects ---
    def plant_defects(self):
        counts = {code: self.n(cnt) for code, _desc, cnt in ref.DEFECTS}
        used_clients: set[str] = set()

        def fresh_clients(k, pred=lambda c: True):
            pool = [c for c in self.clients if c["client_id"] not in used_clients and pred(c)]
            chosen = self.r.sample(pool, k)
            used_clients.update(c["client_id"] for c in chosen)
            return chosen

        # DUP_CLIENT: a second record for a living will client, name variant, same DOB.
        dup_ids = []
        for orig in fresh_clients(counts["DUP_CLIENT"], lambda c: not c["date_of_death"] and c["date_of_birth"]):
            d = self.new_client(orig["office_code"], D(date.fromisoformat(orig["date_of_birth"])), None)
            variant = self.r.randrange(3)
            d["given_name"] = orig["given_name"].upper() if variant == 0 else orig["given_name"]
            d["family_name"] = orig["family_name"] + " " if variant == 1 else orig["family_name"].lower() if variant == 2 else orig["family_name"]
            d["postcode"] = orig["postcode"]
            d["street_address"] = orig["street_address"]
            opened = self.between(WIN_START, WIN_END)
            d["created_date"] = iso(opened)
            self.new_matter(d, "WIL", opened, None)
            used_clients.add(d["client_id"])
            dup_ids.append(f"{d['client_id']}={orig['client_id']}")
        self.truth["DUP_CLIENT"] = dup_ids

        chosen = fresh_clients(counts["MISSING_DOB"])
        for c in chosen:
            c["date_of_birth"] = ""
        self.truth["MISSING_DOB"] = [c["client_id"] for c in chosen]

        chosen = fresh_clients(counts["BAD_POSTCODE"])
        for c in chosen:
            c["postcode"] = str([2000, 2480, 3000, 800, 6000][self.r.randrange(5)] + self.r.randrange(50))
        self.truth["BAD_POSTCODE"] = [c["client_id"] for c in chosen]

        # TXN_AFTER_DEATH: a direct debit that was never cancelled.
        died = [(c, m) for c, m, _o, _cl in self.fa_matters if c["date_of_death"] and D(date.fromisoformat(c["date_of_death"])) + 40 <= AS_AT]
        ids = []
        for c, m in self.r.sample(died, counts["TXN_AFTER_DEATH"]):
            self._tid += 1
            day = D(date.fromisoformat(c["date_of_death"])) + self.between(5, 40)
            self.txns.append({"txn_id": f"T{self._tid:08d}", "matter_id": m["matter_id"], "txn_date": iso(day),
                              "category": "Utilities", "direction": "OUT", "amount_cents": str(-self.money(8_000, 45_000))})
            ids.append(f"T{self._tid:08d}")
        self.truth["TXN_AFTER_DEATH"] = ids

        pool = [m for m in self.matters]
        picks = self.r.sample(pool, counts["UNKNOWN_OFFICER"] + counts["CLOSED_BEFORE_OPENED"])
        for m in picks[: counts["UNKNOWN_OFFICER"]]:
            m["officer_id"] = f"O9{self.between(10, 99)}"
        self.truth["UNKNOWN_OFFICER"] = [m["matter_id"] for m in picks[: counts["UNKNOWN_OFFICER"]]]
        cbo = [m for m in picks[counts["UNKNOWN_OFFICER"]:]]
        for m in cbo:
            opened = D(date.fromisoformat(m["opened_date"]))
            m["closed_date"] = iso(opened - self.between(1, 60))
            m["status"] = "Closed"
        self.truth["CLOSED_BEFORE_OPENED"] = [m["matter_id"] for m in cbo]

        # FUTURE_EVENT: year typo on a reached milestone (not REFERRAL).
        cand = [i for i, e in enumerate(self.events) if e["event_type"] != "REFERRAL"]
        ids = []
        for i in self.r.sample(cand, counts["FUTURE_EVENT"]):
            e = self.events[i]
            d_ = date.fromisoformat(e["event_date"])
            e["event_date"] = d_.replace(year=ref.AS_AT[0] + 1, day=min(d_.day, 28)).isoformat()
            ids.append(f"{e['matter_id']}:{e['event_type']}")
        self.truth["FUTURE_EVENT"] = ids


def write_csv(path: Path, rows: list[dict], key: str | tuple[str, ...]):
    keys = (key,) if isinstance(key, str) else key
    rows = sorted(rows, key=lambda r: tuple(r[k] for k in keys))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    ap.add_argument("--scale-pct", type=int, default=100)
    a = ap.parse_args()
    g = Gen(a.scale_pct)
    g.build()
    out = Path(a.out)
    land = out / "landing"
    write_csv(land / "clients.csv", g.clients, "client_id")
    write_csv(land / "matters.csv", g.matters, "matter_id")
    write_csv(land / "matter_events.csv", g.events, ("matter_id", "event_date", "event_type"))
    write_csv(land / "transactions.csv", g.txns, "txn_id")
    write_csv(land / "complaints.csv", g.complaints, "complaint_id")
    write_csv(land / "officers.csv", g.officers, "officer_id")
    write_csv(land / "offices.csv", [{"office_code": c, "office_name": n, "region": r} for c, n, r, _w in ref.OFFICES], "office_code")
    write_csv(land / "matter_types.csv", [{"matter_type": c, "matter_type_name": n} for c, n, _w in ref.MATTER_TYPES], "matter_type")
    write_csv(land / "complaint_categories.csv", [{"category_code": c, "category_name": n} for c, n, _w in ref.COMPLAINT_CATEGORIES], "category_code")
    truth = out / "truth"
    truth.mkdir(parents=True, exist_ok=True)
    (truth / "defects.json").write_text(json.dumps({k: sorted(v) for k, v in g.truth.items()}, indent=1) + "\n")
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(land.glob("*.csv"))}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print({p.name: sum(1 for _ in p.open()) - 1 for p in sorted(land.glob("*.csv"))})
    print({k: len(v) for k, v in g.truth.items()})


if __name__ == "__main__":
    main()
