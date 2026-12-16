import json
from pathlib import Path
from typing import Iterable

KB_DIR = Path(__file__).resolve().parent / 'kb'
REQUIRED_STRING_FIELDS = ('id', 'title', 'category', 'content')


def validate_kb_entry(entry: object, source: str = '<memory>') -> dict:
    """Validate a single KB entry dictionary and return a normalized copy."""
    if not isinstance(entry, dict):
        raise ValueError(f'KB entry in {source} must be a JSON object.')

    normalized = {}
    for field in REQUIRED_STRING_FIELDS:
        value = entry.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"KB entry in {source} is missing non-empty string field '{field}'.")
        normalized[field] = value.strip()

    keywords = entry.get('keywords')
    if not isinstance(keywords, list) or not keywords:
        raise ValueError(f"KB entry in {source} must define a non-empty 'keywords' list.")

    cleaned_keywords = []
    for kw in keywords:
        if not isinstance(kw, str) or not kw.strip():
            raise ValueError(f"KB entry in {source} contains an invalid keyword.")
        cleaned_keywords.append(kw.strip().lower())

    normalized['keywords'] = cleaned_keywords
    return normalized


def load_kb_entries(kb_dir: Path | str | None = None) -> list[dict]:
    """Load and validate all JSON KB entries from the specified directory."""
    directory = Path(kb_dir) if kb_dir is not None else KB_DIR
    if not directory.exists() or not directory.is_dir():
        raise FileNotFoundError(f'KB directory does not exist: {directory}')

    json_files = sorted(directory.glob('*.json'))
    if not json_files:
        raise ValueError(f'No KB JSON files found in: {directory}')

    entries = []
    seen_ids = set()
    for file_path in json_files:
        try:
            raw = json.loads(file_path.read_text(encoding='utf-8'))
        except json.JSONDecodeError as exc:
            raise ValueError(f'Invalid JSON in {file_path.name}: {exc}') from exc

        validated = validate_kb_entry(raw, source=file_path.name)
        entry_id = validated['id']
        if entry_id in seen_ids:
            raise ValueError(f"Duplicate KB entry id '{entry_id}' in {file_path.name}.")
        seen_ids.add(entry_id)
        entries.append(validated)

    return entries


def format_kb_context(entries: Iterable[dict]) -> str:
    """Format KB entries into a readable context block for LLM prompts."""
    blocks = []
    for entry in entries:
        blocks.append(
            f"[{entry['id']}] {entry['title']} (Category: {entry['category']})\n"
            f"{entry['content']}"
        )
    return '\n\n'.join(blocks)
