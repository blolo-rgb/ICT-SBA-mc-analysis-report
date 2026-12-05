"""
HKDSE ICT 2027 SBA - Multiple-Choice Analysis Report

Reads:  config.json, answer_key.txt, participants.txt
Writes: console report, output/REPORT.TXT,
        5 CSV files in output/, logs/errors.log
"""

import math, csv, json, os, datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
LOG_DIR = os.path.join(BASE_DIR, "logs")

VALID_OPTIONS = set("ABCDE")
VALID_RESPONSES = set("ABCDE-")

DEFAULTS = {
    "gold_percent": 5,
    "silver_percent": 10,
    "bronze_percent": 15,
    "school_award_rule": "average",
    "num_questions": 40,
}


# ---------- Utilities ----------
def _path(folder, filename):
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, filename)


def log_error(msg):
    """Append a timestamped message to logs/errors.log."""
    with open(_path(LOG_DIR, "errors.log"), "a", encoding="utf-8") as f:
        f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")


def load_config():
    """Load config.json with fallback to defaults."""
    path = os.path.join(BASE_DIR, "config.json")
    cfg = DEFAULTS.copy()
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except (json.JSONDecodeError, OSError) as e:
            print(f"[WARN] config.json error: {e} - using defaults")
    return cfg


# ---------- Input ----------
def read_answer_key(filename, n):
    """Read 'Q:A' lines into {int: 'A'}. Invalid lines are logged."""
    key = {}
    path = os.path.join(BASE_DIR, filename)
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            if ":" not in line:
                log_error(f"{filename} line {i}: no ':' -> {line}")
                continue
            q, a = line.split(":", 1)
            a = a.strip().upper()
            if not q.strip().isdigit():
                log_error(f"{filename} line {i}: bad question number -> {line}")
                continue
            q_num = int(q.strip())
            if a not in VALID_OPTIONS:
                log_error(f"{filename} line {i}: bad option -> {line}")
                continue
            if q_num in key:
                log_error(f"{filename} line {i}: duplicate question {q_num}")
                continue
            key[q_num] = a
    missing = [q for q in range(1, n + 1) if q not in key]
    if missing:
        log_error(f"{filename} missing questions: {missing}")
    return key


def read_participants(filename):
    """Read 'id,school,answers' lines into list of dicts."""
    records = []
    path = os.path.join(BASE_DIR, filename)
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != 3:
                log_error(f"{filename} line {i}: malformed -> {line}")
                continue
            records.append({
                "id": parts[0].strip(),
                "school": parts[1].strip(),
                "answers": parts[2].strip().upper(),
            })
    return records


# ---------- Validation ----------
def validate(rec, n):
    """Return error string, or None if record is valid."""
    if not rec["id"]:
        return "missing student ID"
    if not rec["school"]:
        return "missing school name"
    if len(rec["answers"]) != n:
        return f"length {len(rec['answers'])} != {n}"
    bad = {c for c in rec["answers"] if c not in VALID_RESPONSES}
    if bad:
        return f"invalid option(s) {sorted(bad)}"
    return None


# ---------- Processing ----------
def process(participants, key, n):
    """Return scores, schools, per_q_correct."""
    scores, schools = {}, {}
    per_q = {q: 0 for q in range(1, n + 1)}
    seen = set()

    for rec in participants:
        err = validate(rec, n)
        if err:
            print(f"[SKIP] {rec['id']}: {err}")
            log_error(f"SKIP {rec['id']}: {err}")
            continue
        if rec["id"] in seen:
            print(f"[SKIP] duplicate {rec['id']}")
            log_error(f"SKIP duplicate {rec['id']}")
            continue
        seen.add(rec["id"])

        score = sum(1 for i, c in enumerate(rec["answers"], 1)
                    if key.get(i) == c)
        scores[rec["id"]] = score
        schools.setdefault(rec["school"], []).append(score)
        for i, c in enumerate(rec["answers"], 1):
            if key.get(i) == c:
                per_q[i] += 1

    return scores, schools, per_q


def stats(scores, per_q, n_valid):
    """Return (mean, stdev, per-question %)."""
    if not scores:
        return 0.0, 0.0, {q: 0.0 for q in per_q}
    mean = sum(scores.values()) / len(scores)
    stdev = math.sqrt(sum((s - mean) ** 2 for s in scores.values())
                      / len(scores))
    pct = {q: c / n_valid * 100 for q, c in per_q.items()}
    return mean, stdev, pct


def individual_awards(scores, cfg):
    """Return {'Gold': [...], 'Silver': [...], 'Bronze': [...]}.

    Ties at the cutoff score share the award.
    """
    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
    n = len(ranked)

    g = max(1, round(n * cfg["gold_percent"] / 100))
    s = max(1, round(n * cfg["silver_percent"] / 100))
    b = max(1, round(n * cfg["bronze_percent"] / 100))

    def take(start, count):
        if start >= len(ranked):
            return []
        cutoff = ranked[start][1]
        result = []
        i = start
        while i < len(ranked) and (len(result) < count or ranked[i][1] == cutoff):
            result.append(ranked[i])
            i += 1
        return result

    gold = take(0, g)
    silver = take(len(gold), s)
    bronze = take(len(gold) + len(silver), b)

    return {"Gold": gold, "Silver": silver, "Bronze": bronze}


def school_awards(schools, rule):
    """Return schools ranked by total or average."""
    rows = [{"school": k, "total": sum(v),
             "average": sum(v) / len(v), "count": len(v)}
            for k, v in schools.items()]
    if rule == "average":
        rows.sort(key=lambda r: (-r["average"], -r["total"], r["school"]))
    else:
        rows.sort(key=lambda r: (-r["total"], r["school"]))
    return rows


# ---------- Console output ----------
def print_report(schools, mean, stdev, pct, aw, sr, n, n_schools):
    print("=" * 55)
    print("MULTIPLE-CHOICE ANALYSIS REPORT")
    print("=" * 55)
    print(f"Participants       : {n}")
    print(f"Schools            : {n_schools}")
    print(f"Mean score         : {mean:.2f}")
    print(f"Standard deviation : {stdev:.2f}   (population)")

    print("\n-- Participants per School --")
    for s, v in sorted(schools.items()):
        print(f"  {s:20s} {len(v)}")

    print("\n-- Percentage Correct per Question --")
    for q in sorted(pct):
        print(f"  Q{q:02d} {pct[q]:6.2f}%")
    print("  (full list in output/per_question.csv)")

    print("\n-- Individual Awards --")
    for level, winners in aw.items():
        print(f"  {level}: {[(sid, sc) for sid, sc in winners]}")

    print("\n-- School Awards (Top 3) --")
    for i, r in enumerate(sr[:3], 1):
        print(f"  {i}. {r['school']} total={r['total']} "
              f"avg={r['average']:.2f} n={r['count']}")


# ---------- CSV exports ----------
def write_csv(filename, header, rows):
    path = _path(OUTPUT_DIR, filename)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"[OK] {filename}")


def export_all(mean, stdev, pct, aw, sr, schools, n, n_schools):
    write_csv("summary.csv", ["Metric", "Value"], [
        ["Participants", n],
        ["Schools", n_schools],
        ["Mean", f"{mean:.2f}"],
        ["Stdev", f"{stdev:.2f}"],
    ])
    write_csv("per_question.csv", ["Question", "Percent"],
              [[q, f"{pct[q]:.2f}"] for q in sorted(pct)])
    write_csv("individual_awards.csv", ["Award", "ID", "Score"],
              [[lvl, sid, sc]
               for lvl, ws in aw.items()
               for sid, sc in ws])
    write_csv("school_awards.csv",
              ["Rank", "School", "Total", "Average", "Count"],
              [[i, r["school"], r["total"],
                f"{r['average']:.2f}", r["count"]]
               for i, r in enumerate(sr, 1)])
    write_csv("school_participants.csv", ["School", "Participants"],
              [[s, len(v)] for s, v in sorted(schools.items())])


# ---------- Plain-text report ----------
def write_report_txt(mean, stdev, pct, aw, sr, schools,
                     n, n_schools, student_school,
                     filename="REPORT.TXT"):
    def line(ch="-", w=60):
        return ch * w

    path = _path(OUTPUT_DIR, filename)

    with open(path, "w", encoding="utf-8") as f:
        f.write(line("=") + "\n")
        f.write("<< Inter-School ICT Competition >>\n")
        f.write("<< Multiple-Choice Analysis Report >>\n")
        f.write(line("=") + "\n")
        f.write(f"Generated at : "
                f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n\n")

        f.write(line() + "\nINDIVIDUAL AWARDS\n" + line() + "\n")
        for level, winners in aw.items():
            for sid, sc in winners:
                school = student_school.get(sid, "")
                f.write(f"{level:<7} (score {sc:>3}) : "
                        f"{sid}  [{school}]\n")
        f.write("\n")

        f.write(line() + "\nSCHOOL AWARDS\n" + line() + "\n")
        labels = ["1st Place", "2nd Place", "3rd Place"]
        for i, r in enumerate(sr[:3]):
            label = labels[i] if i < len(labels) else f"{i+1}th Place"
            f.write(f"{label} (total {r['total']}, "
                    f"average {r['average']:.2f}) : {r['school']}\n")
        f.write("\n")

        f.write(line() + "\nPARTICIPATION SUMMARY\n" + line() + "\n")
        f.write(f"Total number of participants : {n}\n")
        f.write(f"Total number of schools      : {n_schools}\n\n")
        f.write("Participants per school:\n")
        for s, v in sorted(schools.items()):
            f.write(f"    {s:<20}: {len(v)}\n")
        f.write("\n")

        f.write(line() + "\nSCHOOL RESULTS\n" + line() + "\n")
        f.write(f"{'School':<20}{'Participants':>14}"
                f"{'Total':>10}{'Average':>12}\n")
        f.write(line() + "\n")
        for r in sr:
            f.write(f"{r['school']:<20}{r['count']:>14}"
                    f"{r['total']:>10}{r['average']:>12.2f}\n")
        f.write("\n")

        f.write(line() + "\nPERCENTAGE CORRECT PER QUESTION\n"
                + line() + "\n")
        qs = sorted(pct)
        for i in range(0, len(qs), 3):
            row = "".join(
                f"Q{q:02d} : {pct[q]:6.2f} %       "
                for q in qs[i:i + 3]
            ).rstrip()
            f.write(row + "\n")
        f.write("\n")

        f.write(line() + "\nOVERALL STATISTICS\n" + line() + "\n")
        f.write(f"Mean score          : {mean:.2f}\n")
        f.write(f"Standard deviation  : {stdev:.2f}   (population)\n\n")

        f.write(line("=") + "\nEND OF REPORT\n" + line("=") + "\n")

    print(f"[OK] {filename}")


# ---------- Main ----------
def main():
    cfg = load_config()
    n = cfg["num_questions"]

    _path(LOG_DIR, "errors.log")
    with open(os.path.join(LOG_DIR, "errors.log"), "w",
              encoding="utf-8") as f:
        f.write(f"=== Run {datetime.datetime.now():%Y-%m-%d %H:%M:%S} ===\n")

    key_file = input("Enter answer key filename [answer_key.txt]: ").strip()
    if not key_file:
        key_file = "answer_key.txt"

    data_file = input("Enter participants filename [participants.txt]: ").strip()
    if not data_file:
        data_file = "participants.txt"

    try:
        key = read_answer_key(key_file, n)
        participants = read_participants(data_file)
    except FileNotFoundError as e:
        print(f"[FATAL] Missing input: {e}")
        return

    if not key or not participants:
        print("[FATAL] Empty answer key or participant list")
        return

    scores, schools, per_q = process(participants, key, n)
    if not scores:
        print("[FATAL] No valid records")
        return

    mean, stdev, pct = stats(scores, per_q, len(scores))
    aw = individual_awards(scores, cfg)
    sr = school_awards(schools, cfg["school_award_rule"])

    student_school = {rec["id"]: rec["school"] for rec in participants}

    print_report(schools, mean, stdev, pct, aw, sr,
                 len(scores), len(schools))

    export_all(mean, stdev, pct, aw, sr, schools,
               len(scores), len(schools))

    write_report_txt(mean, stdev, pct, aw, sr, schools,
                     len(scores), len(schools), student_school)


if __name__ == "__main__":
    main()