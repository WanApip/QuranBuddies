
import re
import unicodedata


# Routing metadata only.
# This is not the production Quranic knowledge base.

JUZ30_SURAHS = {
    78: ("An-Naba", 40, ["naba", "an naba"]),
    79: ("An-Naziat", 46, ["naziat", "an naziat"]),
    80: ("Abasa", 42, ["abasa"]),
    81: ("At-Takwir", 29, ["takwir", "at takwir"]),
    82: ("Al-Infitar", 19, ["infitar", "al infitar"]),
    83: ("Al-Mutaffifin", 36, [
        "mutaffifin", "al mutaffifin"
    ]),
    84: ("Al-Inshiqaq", 25, [
        "inshiqaq", "insyiqaq",
        "al inshiqaq", "al insyiqaq"
    ]),
    85: ("Al-Buruj", 22, ["buruj", "al buruj"]),
    86: ("At-Tariq", 17, ["tariq", "at tariq"]),
    87: ("Al-Ala", 19, ["ala", "al ala"]),
    88: ("Al-Ghashiyah", 26, [
        "ghashiyah", "ghasyiyah",
        "al ghashiyah", "al ghasyiyah"
    ]),
    89: ("Al-Fajr", 30, ["fajr", "al fajr"]),
    90: ("Al-Balad", 20, ["balad", "al balad"]),
    91: ("Ash-Shams", 15, [
        "shams", "syams",
        "ash shams", "asy syams"
    ]),
    92: ("Al-Layl", 21, [
        "layl", "lail", "al layl", "al lail"
    ]),
    93: ("Ad-Duha", 11, [
        "duha", "dhuha", "ad duha", "ad dhuha"
    ]),
    94: ("Ash-Sharh", 8, [
        "sharh", "ash sharh",
        "inshirah", "al inshirah",
        "insyirah", "al insyirah"
    ]),
    95: ("At-Tin", 8, ["tin", "at tin"]),
    96: ("Al-Alaq", 19, ["alaq", "al alaq"]),
    97: ("Al-Qadr", 5, [
        "qadr", "qadar", "al qadr"
    ]),
    98: ("Al-Bayyinah", 8, [
        "bayyinah", "baiyinah",
        "al bayyinah", "al baiyinah"
    ]),
    99: ("Az-Zalzalah", 8, [
        "zalzalah", "az zalzalah"
    ]),
    100: ("Al-Adiyat", 11, [
        "adiyat", "al adiyat"
    ]),
    101: ("Al-Qariah", 11, [
        "qariah", "al qariah"
    ]),
    102: ("At-Takathur", 8, [
        "takathur", "takasur",
        "at takathur", "at takasur"
    ]),
    103: ("Al-Asr", 3, ["asr", "al asr"]),
    104: ("Al-Humazah", 9, [
        "humazah", "al humazah"
    ]),
    105: ("Al-Fil", 5, ["fil", "al fil"]),
    106: ("Quraysh", 4, [
        "quraysh", "quraish", "quraisy"
    ]),
    107: ("Al-Maun", 7, ["maun", "al maun"]),
    108: ("Al-Kawthar", 3, [
        "kawthar", "kauthar", "kausar",
        "al kawthar", "al kauthar", "al kausar"
    ]),
    109: ("Al-Kafirun", 6, [
        "kafirun", "al kafirun"
    ]),
    110: ("An-Nasr", 3, ["nasr", "an nasr"]),
    111: ("Al-Masad", 5, [
        "masad", "al masad", "al lahab", "lahab"
    ]),
    112: ("Al-Ikhlas", 4, [
        "ikhlas", "al ikhlas"
    ]),
    113: ("Al-Falaq", 5, [
        "falaq", "al falaq"
    ]),
    114: ("An-Nas", 6, [
        "nas", "an nas"
    ])
}


# Common examples outside Juz 30.
# This is deliberately not an exhaustive alias list.

OUTSIDE_SCOPE_ALIASES = {
    1: ["al fatihah", "fatihah"],
    2: ["al baqarah", "baqarah"],
    3: ["ali imran", "al imran"],
    4: ["an nisa"],
    5: ["al maidah"],
    12: ["surah yusuf"],
    18: ["al kahf", "al kahfi", "kahf"],
    19: ["surah maryam"],
    36: ["ya sin", "yasin"],
    55: ["ar rahman"],
    56: ["al waqiah"],
    67: ["al mulk"],
    77: ["al mursalat"]
}


def normalize_text(text):

    text = unicodedata.normalize(
        "NFKD", text.casefold()
    )

    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )

    text = re.sub(r"['’‘`]", "", text)

    text = re.sub(
        r"[^\w\s]",
        " ",
        text
    )

    return " ".join(text.split())


def is_juz30(surah_no):

    return surah_no in JUZ30_SURAHS


def get_surah_name(surah_no):

    record = JUZ30_SURAHS.get(surah_no)

    return record[0] if record else None


def get_verse_count(surah_no):

    record = JUZ30_SURAHS.get(surah_no)

    return record[1] if record else None


def is_valid_ayah(surah_no, ayah_no):

    count = get_verse_count(surah_no)

    return (
        count is not None
        and 1 <= ayah_no <= count
    )


def find_surah_numbers(text):

    normalized = normalize_text(text)

    matches = set()

    aliases_by_number = {
        number: record[2]
        for number, record in JUZ30_SURAHS.items()
    }

    aliases_by_number.update(
        OUTSIDE_SCOPE_ALIASES
    )

    for number, aliases in aliases_by_number.items():

        for alias in aliases:

            pattern = (
                r"(?<!\w)"
                + re.escape(alias)
                + r"(?!\w)"
            )

            for match in re.finditer(
                pattern, normalized
            ):

                # Short or ordinary words can be
                # ambiguous, so require Quranic context.
                if alias in {
                    "ala", "tin", "nas", "asr", "ikhlas"
                }:

                    has_context = bool(
                        re.search(
                            r"\b(surah|surat|ayah|ayat|verse)\b",
                            normalized
                        )
                    )

                    if not has_context:
                        continue

                matches.add(number)

    return sorted(matches)


def self_check():

    assert len(JUZ30_SURAHS) == 37

    assert set(JUZ30_SURAHS) == set(
        range(78, 115)
    )

    assert sum(
        record[1]
        for record in JUZ30_SURAHS.values()
    ) == 564


if __name__ == "__main__":

    self_check()

    print("Juz 30 Surahs:", len(JUZ30_SURAHS))

    print(
        "Total verses:",
        sum(r[1] for r in JUZ30_SURAHS.values())
    )

    print("PASS: Metadata checks completed.")
