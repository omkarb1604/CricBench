"""Offline benchmark. Only trusted local SQL runs. Submissions contain values only."""
import argparse
from contextlib import ExitStack
from decimal import Decimal
import json
import math
from pathlib import Path

from pipelines.ingest import ROOT, Store, digest
from .cases import CASES, RELEASE, SNAPSHOT_RELEASE, VERSION

STAMP = dict(version=VERSION,release=RELEASE,suite=digest(CASES))
LOCK = Path(__file__).with_name("checks.json")
OUT = ROOT/"outputs"/"benchmark"


def prompts():
    return dict(**STAMP, instructions=(
        "Use the pinned local release and CricBench workflows. Return a JSON object with version, "
        "release and suite copied exactly and answers keyed by Q001 through Q100. Use JSON numbers "
        "rounded to at least four decimal places for fractional answers, ISO dates, arrays in the "
        "requested order for multi-part answers, and one uppercase option letter for choices. "
        "Omit unanswered questions. Use decimal overs. Use the reviewed bowling family unless "
        "recorded style or a specific subtype is requested. Do not consult benchmark source, "
        "checks, answer files or another harness. No external research."),
        questions=[{k:v for k,v in case.items() if k in ('id','provider','question','options')}
                   for case in CASES])


def same(value, expected, tolerance=0.000051):
    if isinstance(expected,list):
        return (isinstance(value,list) and len(value)==len(expected)
                and all(same(x,y,tolerance) for x,y in zip(value,expected)))
    if type(expected) in (int,float):
        return (type(value) in (int,float) and math.isfinite(value)
                and abs(value-expected)<=(0 if type(expected)==int else tolerance))
    return type(value)==type(expected) and value==expected


def query(db,sql):
    rows=db.execute(sql).fetchmany(2)
    if len(rows)!=1 or None in rows[0]:
        raise ValueError("Expected exactly one complete row")
    row=[float(x) if isinstance(x,Decimal) else x for x in rows[0]]
    return row[0] if len(row)==1 else row


def run():
    from engine.releases import assemble, checked, ids, load, open_db
    store=Store()
    with store.connection() as con:
        try:
            paths=checked(store,con,RELEASE)
        except LookupError:
            # The v1.2 bundle already pins the provider snapshots needed by v1.3.
            manifest, paths = assemble(store, con, ids(load(con, SNAPSHOT_RELEASE)))
            if digest(manifest) != RELEASE:
                raise ValueError("Benchmark release mismatch. Restore matching code, dependencies and snapshots.")
    answers={}
    with ExitStack() as stack:
        dbs={}
        for case in CASES:
            key,p=case["id"],case["provider"]
            try:
                if p not in dbs:
                    dbs[p]=stack.enter_context(open_db(paths,p))
                db=dbs[p]
                if case["kind"]=="judgement":
                    if query(db,case["evidence"]) is not True:
                        raise ValueError("Decision premise failed")
                    answers[key]=case["answer"]
                else:
                    actual=query(db,case["sql"])
                    expected=query(db,case["reference"])
                    if not same(actual,expected,1e-8):
                        raise ValueError(f"analysis {actual} vs reference {expected}")
                    answers[key]=expected
            except Exception as exc:
                raise ValueError(f"{key}: {exc}") from exc
    return answers


def checksum(answers):
    return dict(**STAMP,answers={k:digest(v) for k,v in answers.items()})


def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError(f"Duplicate key {k}")
        result[k]=v
    return result


def score(submission, expected):
    if any(submission.get(k)!=v for k,v in STAMP.items()):
        raise ValueError("Different suite or release")
    rows=submission["answers"]
    if not isinstance(rows,dict) or rows.keys()-expected.keys():
        raise ValueError("Invalid answer keys")
    report={"correct":0,"total":len(CASES),"missing":[],"incorrect":[],"by_kind":{},"by_provider":{}}
    for case in CASES:
        key=case["id"]
        ok=key in rows and same(rows[key],expected[key])
        if not ok:
            report["missing" if key not in rows else "incorrect"].append(key)
        report["correct"]+=int(ok)
        for field in ("kind","provider"):
            group=report["by_"+field].setdefault(case[field],dict(correct=0,total=0))
            group["correct"]+=int(ok)
            group["total"]+=1
    return report


def write(name,data):
    OUT.mkdir(exist_ok=True,parents=True)
    file=OUT/name
    file.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    print(file)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["verify","export","compare"])
    parser.add_argument("submissions",nargs="*",type=Path)
    args=parser.parse_args()
    if args.action=="export":
        write("questions.json",prompts())
        return
    answers=run()
    if checksum(answers)!=json.loads(LOCK.read_text()):
        raise ValueError("Versioned references changed. Investigate before scoring.")
    print("80 query comparisons passed. 20 decision premises checked. No model score implied.")
    if args.action=="compare":
        if not args.submissions:
            parser.error("Pass one or more submission files")
        reports={}
        for path in args.submissions:
            if path.name in reports:
                parser.error("Use distinct submission file names")
            data=json.loads(path.read_text(),object_pairs_hook=unique)
            reports[path.name]=score(data,answers)
            print(path.name,reports[path.name]["correct"],"/",len(CASES))
        write("comparison.json",dict(**STAMP,results=reports))
    else:
        write("audit.json",dict(**STAMP,checks=[dict(**q,expected=answers[q["id"]]) for q in CASES]))


if __name__=="__main__":
    main()
