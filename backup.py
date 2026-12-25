from datetime import datetime, timezone
from pathlib import Path
import sqlite3

import db


def create_backup(db_path=db.DB_PATH, backup_dir="backups", keep=10):
    source_path = Path(db_path)
    if not source_path.exists():
        raise FileNotFoundError(f"Database not found: {source_path}")
        
    dest_dir = Path(backup_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest_path = dest_dir / f"{source_path.stem}_{timestamp}.db"
    
    src = sqlite3.connect(source_path)
    dst = sqlite3.connect(dest_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
        
    backups = sorted(
        dest_dir.glob(f"{source_path.stem}_*.db"),
        key=lambda p: p.name,
        reverse=True,
    )
    for old in backups[keep:]:
        old.unlink()
        
    return dest_path
    
    
if __name__ == "__main__":
    path = create_backup()
    print(f"Backup created: {path} ({path.stat().st_size} bytes)")