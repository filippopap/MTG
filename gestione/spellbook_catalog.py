"""Optional administrator CLI: python -m gestione.spellbook_catalog [variants.json.gz]."""
import argparse,gzip,io,time
from pathlib import Path
from core.runtime import data_dir
from services.spellbook_bulk import BulkCatalog,variants

def main():
    parser=argparse.ArgumentParser(description="Importa il catalogo locale Commander Spellbook")
    parser.add_argument("file",nargs="?",type=Path,help="File bulk JSON o JSON.GZ già scaricato")
    parser.add_argument("--data-dir",type=Path,default=data_dir())
    args=parser.parse_args();catalog=BulkCatalog(args.data_dir/"spellbook.sqlite3")
    if args.file:
        with args.file.open("rb") as binary:
            if binary.peek(2)[:2]==b"\x1f\x8b":
                with gzip.GzipFile(fileobj=binary) as gz,io.TextIOWrapper(gz,encoding="utf-8-sig") as src:catalog.import_rows(variants(src))
            else:
                with io.TextIOWrapper(binary,encoding="utf-8-sig") as src:catalog.import_rows(variants(src))
    else:
        catalog.start()
        while catalog.status()["running"]:
            print(f"Varianti elaborate: {catalog.status()['processed']:,}",end="\r",flush=True);time.sleep(1)
        if catalog.status()["error"]:raise SystemExit(catalog.status()["error"])
    print(f"Catalogo SQLite: {catalog.snapshot()['count']:,} varianti.")
if __name__=="__main__":main()
