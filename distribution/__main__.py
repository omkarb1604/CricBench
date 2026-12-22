"""Offline handoff of the active release, without owner settings or history."""
import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from engine.releases import PROVIDERS, active, assemble, capture, load, versions
from pipelines.ingest import ROOT, Store, digest, inventory, publish, now
from distribution import matches

CATALOG = ROOT / "distribution/catalog.json"
OUTPUT = ROOT / "outputs/distribution"


def checksum(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1048576), b""):
        h.update(block)
    return h.hexdigest()


def files(bundle):
    if bundle["format"] != 1 or set(bundle["providers"]) != set(PROVIDERS):
        raise ValueError("Expected all four providers")
    seen = set()
    for provider, manifest in bundle["providers"].items():
        for group in ("inputs", "outputs"):
            for name, info in manifest[group].items():
                key = f"{provider}/{group}/{name}"
                if (any(c in name for c in "\\:\0") or
                        any(part in ("", ".", "..") for part in name.split("/")) or
                        key.casefold() in seen):
                    raise ValueError("Unsafe or duplicate member")
                seen.add(key.casefold())
                yield key, info, provider, group, name


def build(store, limited=False):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT) as tmp:
        stage = Path(tmp)
        path = stage/"data.zip"
        with ZipFile(path, "x", ZIP_DEFLATED, compresslevel=1) as z:
            if limited:
                raw, out = stage/"raw", stage/"out"
                raw.mkdir()
                out.mkdir()
                checks = matches.build(store, store.current("cricsheet"), raw, out)
                name = "CricBench-matches-"+digest(inventory(out))[:12]+".zip"
                z.writestr("checks.json", json.dumps(checks))
                for folder in (raw, out):
                    for item in folder.iterdir():
                        z.write(item, item.name)
            else:
                key = capture(store)
                with store.connection() as con:
                    bundle = load(con, key)
                name = "CricBench-data-"+key[:12]+".zip"
                z.writestr("manifest.json", json.dumps(bundle, sort_keys=True))
                z.writestr("NOTICE.txt", matches.NOTICE +
                           "Private multi-provider archive. Review terms before sharing.")
                for member, _, p, group, rel in files(bundle):
                    folder = store.folder(bundle["providers"][p], raw=group=="inputs")
                    z.write(folder/rel, member)
        with path.open("rb") as f:
            sha = checksum(f)
        dest = OUTPUT/name
        if dest.exists():
            raise FileExistsError(dest)
        path.rename(dest)
        print(dest, sha)


# The original private ZIP predates master-first views. Only this exact manifest
# can be upgraded, after verifying its archive and all immutable provider files.
ORIGINAL = "5abe436e752c64fdc1941276bb0dde63922aa72d4990baea20517a52e564f8d6"


def register(store, bundle, stage):
    with store.connection(write=True) as con:
        current = active(con)
        ids = {}
        for provider, entry in bundle["providers"].items():
            manifest = dict(entry)
            for field in ("schema", "relations", "report"):
                manifest.pop(field)
            key = manifest.pop("id")
            if digest(manifest) != key or current.get(provider, key) != key:
                raise ValueError("Invalid manifest or different active data. Use a clean checkout.")
            ids[provider] = key
            for group, base in (("inputs", store.sources), ("outputs", store.canonical)):
                expected = manifest[group]
                folder = stage/provider/group
                if inventory(folder) != expected:
                    raise ValueError("Damaged snapshot")
                publish(folder, base/digest(expected), expected)
            con.execute("insert or ignore into releases values (?,?)", (key,json.dumps(manifest)))
        current_bundle = assemble(store, con, ids)[0]
        if digest(bundle) == ORIGINAL:
            bundle = current_bundle
        if current_bundle != bundle:
            raise ValueError("Release verification failed")
        con.execute("create table if not exists bundles(id text primary key,created text,manifest text)")
        con.execute("insert or ignore into bundles values (?,?,?)", (digest(bundle),now(),json.dumps(bundle)))
        load(con, digest(bundle))
        con.executemany("insert or replace into active values (?,?)", ids.items())
        return digest(bundle)


def install(store, path, expected=None):
    with path.open("rb") as stream:
        sha = checksum(stream)
        if expected is None:
            expected = json.loads(CATALOG.read_text())["sha256"]
        if sha != expected:
            raise ValueError("ZIP checksum mismatch. Check the download and code version.")
        with ZipFile(stream) as z:
            bundle = json.loads(z.read("manifest.json"))
            if bundle["versions"] != versions() and digest(bundle) != ORIGINAL:
                raise ValueError("Use the matching CricBench release")
            entries = list(files(bundle))
            names = {"manifest.json", "NOTICE.txt"} | {e[0] for e in entries}
            if names != set(z.namelist()) or len(names) != len(z.namelist()):
                raise ValueError("Unexpected ZIP contents")
            store.canonical.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=store.canonical) as tmp:
                for key, info, *_ in entries:
                    if z.getinfo(key).file_size != info["bytes"]:
                        raise ValueError("Wrong member size")
                    dest = Path(tmp)/key
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(key) as src, dest.open("xb") as dst:
                        shutil.copyfileobj(src, dst, 1048576)
                installed = register(store, bundle, Path(tmp))
        print("Installed", installed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True, dest="action")
    sub.add_parser("build").add_argument("--matches", action="store_true")
    command = sub.add_parser("install")
    command.add_argument("path", type=Path)
    command.add_argument("--sha256", help="Trusted checksum for a custom build")
    args = parser.parse_args()
    if args.action == "build":
        build(Store(), args.matches)
    else:
        install(Store(), args.path, args.sha256)
