"""Object storage adapter (raw uploaded CSVs/PDFs)."""
from pathlib import Path


class LocalStorage:
    def __init__(self, base_dir: str):
        self.base = Path(base_dir)
        self.base.mkdir(parents=True, exist_ok=True)

    def put(self, key: str, data: bytes) -> str:
        path = self.base / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return f"file://{path.resolve()}"

    def get(self, key: str) -> bytes:
        return (self.base / key).read_bytes()

    def list(self, prefix: str = "") -> list:
        return [
            str(p.relative_to(self.base))
            for p in self.base.rglob("*") if p.is_file() and str(p.relative_to(self.base)).startswith(prefix)
        ]
