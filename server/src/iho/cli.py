"""`iho` command: export, import and snapshot an instance. Reads the same IHO_* settings as the server.

    iho export /backups/move.tar.gz
    iho import /backups/move.tar.gz [--force]
    iho backup-now          one snapshot into IHO_BACKUP_DIR, with the same retention as the schedule

Import into a running server is not supported: stop it, import, start it.
"""
from __future__ import annotations

import argparse
import json
import logging
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

from iho.backup import BackupError, BackupScheduler, export_snapshot, import_snapshot
from iho.config import get_settings
from iho.errors import IhoError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iho", description="InHouseOS instance tools")
    sub = parser.add_subparsers(dest="command", required=True)
    exp = sub.add_parser("export", help="write a snapshot of the instance to a .tar.gz")
    exp.add_argument("file", type=Path)
    exp.add_argument("--company-export", action="store_true",
                     help="customer data only: Playbook and company tables; never a recovery snapshot")
    imp = sub.add_parser("import", help="restore a snapshot into the data dir (server stopped)")
    imp.add_argument("file", type=Path)
    imp.add_argument("--force", action="store_true", help="move the current data aside and restore anyway")
    sub.add_parser("backup-now", help="one snapshot into IHO_BACKUP_DIR, with retention")
    leave = sub.add_parser("offboard-person", help="apply a recorded membership removal")
    leave.add_argument("email")
    leave.add_argument("--by", required=True)
    leave.add_argument("--at", required=True, type=float)
    args = parser.parse_args(argv)

    settings = get_settings()
    try:
        if args.command == "export":
            logging.basicConfig(level=logging.INFO)
            manifest = export_snapshot(settings, args.file, company_export=args.company_export)
        elif args.command == "import":
            manifest = import_snapshot(settings, args.file, force=args.force)
        elif args.command == "offboard-person":
            from iho.agents import AgentStore
            from iho.gitstore import GitStore
            from iho.links import LinkStore
            from iho.offboarding import Deactivations, Offboarding
            from iho.tracker.service import Tracker

            db = settings.db_path
            service = Offboarding(Deactivations(db), agents=AgentStore(db, settings.link_ttl_seconds),
                                  links=LinkStore(db), tracker=Tracker(db), git=GitStore(settings.repos_dir))
            service.deactivate(args.email, by=args.by, at=datetime.fromtimestamp(args.at, UTC),
                               allow_self=True)
            service.purge_due()
            return 0
        else:
            scheduler = BackupScheduler(settings)
            if not scheduler.enabled:
                print("IHO_BACKUP_DIR is not set.", file=sys.stderr)
                return 2
            scheduler.run_once()
            print(json.dumps(scheduler.last, indent=2))
            return 0
    except (sqlite3.Error, ValueError, KeyError, TypeError):
        print("Diagnostic data unavailable or invalid.", file=sys.stderr)
        return 1
    except (BackupError, IhoError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps({"created_at": manifest["created_at"], "repos": len(manifest["repos"]),
                      "db": bool(manifest["db"])}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
