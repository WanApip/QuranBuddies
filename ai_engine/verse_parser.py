
import re
import unicodedata

if __package__:
    from .surah_metadata import (
        find_surah_numbers,
        is_juz30,
        is_valid_ayah,
        get_surah_name,
        normalize_text
    )
else:
    from surah_metadata import (
        find_surah_numbers,
        is_juz30,
        is_valid_ayah,
        get_surah_name,
        normalize_text
    )


class VerseParser:

    @staticmethod
    def result(
        status,
        surah_no=None,
        ayah_no=None
    ):

        return {
            "status": status,
            "surah_no": surah_no,
            "surah_name": get_surah_name(surah_no),
            "ayah_no": ayah_no,
            "verse_id": (
                f"{surah_no}:{ayah_no}"
                if surah_no is not None
                and ayah_no is not None
                else None
            )
        }

    def validate(self, surah_no, ayah_no):

        if not 1 <= surah_no <= 114:

            return self.result(
                "invalid_surah",
                surah_no,
                ayah_no
            )

        if not is_juz30(surah_no):

            return self.result(
                "outside_scope",
                surah_no,
                ayah_no
            )

        if ayah_no is None:

            return self.result(
                "surah_only",
                surah_no
            )

        if not is_valid_ayah(
            surah_no, ayah_no
        ):

            return self.result(
                "invalid_ayah",
                surah_no,
                ayah_no
            )

        return self.result(
            "valid",
            surah_no,
            ayah_no
        )

    def parse(self, text):

        if not isinstance(text, str):

            raise TypeError(
                "Input must be a string."
            )

        raw = unicodedata.normalize(
            "NFKC", text.strip()
        )

        normalized = normalize_text(raw)

        named_surahs = set(
            find_surah_numbers(raw)
        )

        # Recognise explicit Surah numbers.
        numbered_surahs = {
            int(number)
            for number in re.findall(
                r"\b(?:surah|surat|chapter)"
                r"\s*(\d+)\b",
                normalized
            )
        }

        known_surahs = (
            named_surahs | numbered_surahs
        )

        # Examples: 113:2, 105:1
        numeric_refs = re.findall(
            r"(?<!\d)(\d+)\s*:\s*(\d+)(?!\d)",
            raw
        )

        # Multiple references and verse ranges are
        # not supported by this initial parser.
        has_range = bool(
            re.search(
                r"\d+\s*[-–—]\s*\d+",
                raw
            )
            or re.search(
                r"\d+\s+(?:to|hingga|sampai)\s+\d+",
                normalized
            )
        )

        if (
            len(numeric_refs) > 1
            or len(known_surahs) > 1
            or has_range
        ):

            return self.result(
                "multiple_references"
            )

        if numeric_refs:

            surah_no, ayah_no = map(
                int, numeric_refs[0]
            )

            if (
                known_surahs
                and surah_no not in known_surahs
            ):

                return self.result(
                    "conflicting_reference"
                )

            return self.validate(
                surah_no,
                ayah_no
            )

        # Examples: ayat 2, verse 2, ayah 2
        ayah_matches = re.findall(
            r"\b(?:ayat|verse|ayah|verses)"
            r"\s*(?:ke\s*)?(\d+)\b",
            normalized
        )

        if len(ayah_matches) > 1:

            return self.result(
                "multiple_references"
            )

        ayah_no = (
            int(ayah_matches[0])
            if ayah_matches
            else None
        )

        if known_surahs:

            surah_no = next(
                iter(known_surahs)
            )

            return self.validate(
                surah_no,
                ayah_no
            )

        if ayah_no is not None:

            return self.result(
                "missing_surah",
                ayah_no=ayah_no
            )

        return self.result("not_found")
