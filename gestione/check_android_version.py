"""CI: require an incremented native version when offline/native inputs change."""
import argparse
import json
import subprocess
from core.android_distribution import version_code
from core.android_inputs import fingerprint, relevant

def git(*args):
    return subprocess.check_output(["git",*args])

def read(ref,path):
    return git("show",f"{ref}:{path}")

def identity(ref):
    paths=git("ls-tree","-r","--name-only","-z",ref).decode().split("\0")
    return fingerprint((p for p in paths if relevant(p)),lambda p:read(ref,p))

def native_version(ref):
    return json.loads(read(ref,"mobile/android/package.json"))["version"]

def check(base, head):
    old,new=native_version(base),native_version(head)
    if version_code(new)<version_code(old):
        raise ValueError(f"Versione Android diminuita: {old} -> {new}")
    if identity(base)!=identity(head) and version_code(new)<=version_code(old):
        raise ValueError(f"Sorgenti Android/offline modificati senza incremento della versione Android ({old}).")
    print(f"Versione Android verificata: {old} -> {new}")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base",default="")
    parser.add_argument("--head",default="HEAD")
    args=parser.parse_args()
    base=args.base
    if not base or not base.strip("0"):
        # New branch: compare all commits since divergence from the default branch.
        try:base=git("merge-base",args.head,"origin/master").decode().strip()
        except subprocess.CalledProcessError:base=args.head+"^"
        if base==git("rev-parse",args.head).decode().strip():base=args.head+"^"
    else:
        # PR base may have advanced since branch divergence.
        base=git("merge-base",base,args.head).decode().strip() if base != args.head else base
    try:check(base,args.head)
    except ValueError as exc:raise SystemExit(str(exc)) from exc

if __name__=="__main__":main()
