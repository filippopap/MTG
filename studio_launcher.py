"""Single platform-independent entry point for the four execution profiles."""
import argparse, os
from pathlib import Path
from core.runtime import PROFILE_CHOICES

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile",choices=PROFILE_CHOICES,default="desktop")
    parser.add_argument("--data-dir",type=Path)
    args,remaining=parser.parse_known_args()
    if args.profile=="desktop":
        if remaining:parser.error("Opzioni non valide per Desktop.")
        if args.data_dir:os.environ["MTG_DATA_DIR"]=str(args.data_dir.expanduser().resolve())
        from desktop.studio import main as launch
        launch()
    else:
        from webapp.server import main as launch
        launch(["--profile",args.profile]+(["--data-dir",str(args.data_dir)] if args.data_dir else [])+remaining)
if __name__=="__main__":main()
