"""CLI de operaciones: python -m app.cli {seed|import <fichero>|sync|eb-link [sesiones.json]}.

Escribe por la misma capa que la API (regla innegociable 4: una sola ruta de escritura).
"""
import argparse
import json
import sys
from pathlib import Path

from app.db import SessionLocal
from app.importing.base import ParserError


def main() -> int:
    parser = argparse.ArgumentParser(prog="finanzas")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed", help="crear las cuentas y su periodo de canal CSV")
    p_import = sub.add_parser("import", help="importar un CSV de movimientos")
    p_import.add_argument("path", type=Path)
    sub.add_parser("sync", help="una pasada del sync con Enable Banking (cron diario)")
    p_link = sub.add_parser("eb-link", help="cargar las sesiones de Enable Banking de la prueba del paso 1")
    p_link.add_argument("path", type=Path, nargs="?", default=Path("/run/secrets/finanzas/eb_sessions.json"))
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.cmd == "seed":
            from app.seed import seed

            print(json.dumps(seed(db)))
        elif args.cmd == "import":
            from app.pipeline.run import run_import

            try:
                result = run_import(db, args.path.read_bytes(), args.path.name)
            except ParserError as e:
                print(f"ERROR de parser: {e}", file=sys.stderr)
                return 1
            print(json.dumps(result, indent=2))
        elif args.cmd == "sync":
            # Sale con 0 aunque falle un banco: el fallo queda en sync_runs y lo enseña Ajustes › Bancos
            from app.domain import clock
            from app.importing.eb_client import EBClient
            from app.models import Account
            from app.sync import sync_all

            runs = sync_all(db, EBClient.from_settings(), clock.today())
            names = {a.id: a.name for a in db.query(Account)}
            for r in runs:
                print(json.dumps({"cuenta": names[r.account_id], "ok": r.ok, "error": r.error,
                                  "nuevos": r.imported, "pendientes": r.pending}))
        elif args.cmd == "eb-link":
            from app.importing.eb_client import EBClient
            from app.sync import load_sessions

            print(json.dumps({"enlazadas": load_sessions(db, EBClient.from_settings(), args.path)}))
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
