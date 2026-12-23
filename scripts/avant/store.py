"""Small JSON stores used as resumable caches. Files stay readable and append-friendly so the daily commit is small."""
import json
import os
from concurrent.futures import ThreadPoolExecutor


def load(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, obj, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, separators=(",", ":") if indent is None else None, indent=indent)
        f.write("\n")
    os.replace(path + ".tmp", path)


class DayFile:
    """One JSON line per day, one file per month, so a daily run rewrites only the current month."""

    def __init__(self, folder):
        self.folder, self.rows = folder, {}
        os.makedirs(folder, exist_ok=True)
        for f in sorted(os.listdir(folder)):
            if f.endswith(".jsonl"):
                with open(os.path.join(folder, f), encoding="utf-8") as fh:
                    for line in fh:
                        r = json.loads(line)
                        self.rows[r["d"]] = r

    def put(self, recs):
        months = set()
        for r in recs:
            self.rows[r["d"]] = r
            months.add(r["d"][:7])
        for m in months:
            p = os.path.join(self.folder, m + ".jsonl")
            with open(p + ".tmp", "w", encoding="utf-8", newline="\n") as f:
                for d in sorted(x for x in self.rows if x[:7] == m):
                    f.write(json.dumps(self.rows[d], separators=(",", ":")) + "\n")
            os.replace(p + ".tmp", p)

    def fill(self, days, fn, workers=4, batch=16, log=print):
        """Compute the missing days in parallel, saving after every batch so an interrupted backfill resumes."""
        need = [d for d in days if d not in self.rows]
        for i in range(0, len(need), batch):
            with ThreadPoolExecutor(workers) as ex:
                self.put(list(ex.map(fn, need[i:i + batch])))
            log(f"  {os.path.basename(self.folder)}: {min(i + batch, len(need))}/{len(need)} days", flush=True)
        return self.rows