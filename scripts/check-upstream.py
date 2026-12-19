import hashlib
import json
from pathlib import Path
import sys


root = Path(__file__).resolve().parent.parent
upstream = json.loads((root / "docker/upstream.json").read_text(encoding="utf-8"))
changed = []
for item in upstream["files"]:
    path = root / item["path"]
    if not path.is_file():
        changed.append(item["path"] + " (ausente)")
        continue
    content = path.read_bytes()
    header = f"blob {len(content)}\0".encode()
    if hashlib.sha1(header + content).hexdigest() != item["sha"]:
        changed.append(item["path"])

if changed:
    print("Arquivos diferentes do original:\n" + "\n".join(changed))
    sys.exit(1)
print(f"{len(upstream['files'])} arquivos originais conferidos. Commit {upstream['commit']}.")
