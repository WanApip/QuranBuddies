"""Build citation details from selected evidence, never from LLM metadata."""

from .evidence_formatter import valid_verse_id


def build_citation_details(citation_ids, evidence):

    if not isinstance(citation_ids, list):
        raise TypeError("Citation IDs must be a list.")

    if not isinstance(evidence, list):
        raise TypeError("Evidence must be a list.")

    grouped = {}

    for row in evidence:

        if not isinstance(row, dict):
            continue

        source_id = row.get("source_id")

        if not isinstance(source_id, str) or not source_id.strip():
            continue

        if source_id not in grouped:

            grouped[source_id] = {
                "source_id": source_id,
                "title": None,
                "url": None,
                "attribution": None,
                "record_ids": [],
                "verse_ids": [],
            }

        item = grouped[source_id]

        for target, original in [
            ("title", "source_title"),
            ("url", "source_url"),
            ("attribution", "source_attribution"),
        ]:

            value = row.get(original)

            if (
                item[target] is None
                and isinstance(value, str)
                and value.strip()
            ):
                item[target] = value

        record_id = row.get("record_id")

        if (
            isinstance(record_id, str)
            and record_id.strip()
            and record_id not in item["record_ids"]
        ):
            item["record_ids"].append(record_id)

        verse_ids = row.get("verse_ids", [])

        if not isinstance(verse_ids, list):
            continue

        for verse_id in verse_ids:

            if (
                valid_verse_id(verse_id)
                and verse_id not in item["verse_ids"]
            ):
                item["verse_ids"].append(verse_id)

    selected = []
    seen = set()

    for source_id in citation_ids:

        if not isinstance(source_id, str):
            continue

        if source_id in seen:
            continue

        if source_id not in grouped:
            continue

        item = grouped[source_id]

        item["verse_ids"].sort(
            key=lambda value: tuple(
                map(int, value.split(":"))
            )
        )

        selected.append(item)
        seen.add(source_id)

    return selected
