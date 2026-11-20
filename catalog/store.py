import copy
import json
from pathlib import Path

from catalog.schema import normalize_item
from engine.errors import UserError

DATA_DIR = Path(__file__).parent / "data"


class Catalog:
    def __init__(self, items):
        self._items = {}
        for item in items:
            if item["id"] in self._items:
                raise ValueError(f"duplicate equipment id: {item['id']}")
            self._items[item["id"]] = item

    def get(self, item_id):
        """The entry with this id (KeyError when unknown)."""
        return self._items[item_id]

    def list(self, category, statuses=None):
        return [i for i in self._items.values()
                if i["category"] == category
                and (statuses is None or i["data_status"] in statuses)]
    
    def with_items(self, items):
        """A new catalog with extra entries (their ids must not clash)."""
        return Catalog([*self._items.values(), *items])
    
    def __len__(self):
        return len(self._items)


def load_catalog(directory=DATA_DIR):
    """Load every *.json file in the folder; a bad entry names its file and id."""
    items = []
    for path in sorted(Path(directory).glob("*.json")):
        try:
            raw_items = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as error:
            raise ValueError(f"{path.name}: not valid JSON ({error})") from None
        for raw in raw_items:
            try:
                items.append(normalize_item(raw))
            except UserError as error:
                item_id = raw.get("id", "?") if isinstance(raw, dict) else "?"
                raise ValueError(f"{path.name}: item {item_id}: {error}") from None
    return Catalog(items)


def engine_specs(item):
    """A copy of the specifications, in the shape the sizing functions expect."""
    return copy.deepcopy(item["specs"])