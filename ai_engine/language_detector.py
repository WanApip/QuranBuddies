
import re
import unicodedata


SUPPORTED_LANGUAGES = {"en", "ms"}


class LanguageDetector:

    # High-information English words.
    ENGLISH_MARKERS = {
        "what", "which", "why", "how", "who",
        "where", "when", "explain", "describe",
        "show", "tell", "about", "please",
        "could", "would", "should", "can",
        "does", "do", "did", "is", "are",
        "was", "were", "the", "and", "of",
        "with", "for", "from", "this", "that",
        "my", "me", "you", "your", "i",
        "feel", "feeling", "sad", "sadness",
        "worried", "worry", "happy", "fear",
        "afraid", "anxious", "anxiety",
        "stress", "stressed", "lonely",
        "difficulty", "difficulties",
        "hardship", "hope", "grateful",
        "gratitude", "story", "stories",
        "lesson", "lessons", "meaning",
        "rule", "rules", "verse", "verses",
        "recommend", "suggest", "help",
        "elephant", "army", "capital",
        "country", "understand", "learn",
        "thank", "thanks", "tired",
        "overwhelmed", "comfort", "recite"
    }

    # High-information Malay words.
    MALAY_MARKERS = {
        "apa", "apakah", "kenapa", "mengapa",
        "bagaimana", "siapa", "siapakah",
        "mana", "dimana", "bila", "bilakah",
        "terangkan", "jelaskan", "huraikan",
        "tunjukkan", "ceritakan", "berikan",
        "tolong", "boleh", "minta",
        "saya", "aku", "awak", "anda",
        "kami", "kita", "ini", "itu",
        "ialah", "adalah", "yang", "dan",
        "dengan", "untuk", "daripada",
        "kepada", "dalam", "tentang",
        "berasa", "rasa", "perasaan",
        "sedih", "kesedihan", "bimbang",
        "kebimbangan", "gembira", "takut",
        "risau", "gelisah", "tekanan",
        "kesunyian", "sunyi", "kesukaran",
        "kesusahan", "harapan", "bersyukur",
        "kesyukuran", "kisah", "cerita",
        "pengajaran", "maksud", "makna",
        "hukum", "ayat", "cadangkan",
        "cadangan", "bantu", "bantuan",
        "tentera", "bergajah", "gajah",
        "ibu", "negara", "faham", "belajar",
        "terima", "kasih", "penat",
        "kecewa", "susah", "tenang",
        "ketenangan", "nak", "tak",
        "macam", "sangat", "lah", "ke",
        "ni", "tu", "sikit", "tertekan",
        "bacaan", "sebutan", "betul"
    }

    # Shared Quranic terms should not determine
    # whether the user's language is Malay or English.
    NEUTRAL_TERMS = {
        "quran", "quranic", "al", "surah",
        "tajweed", "tajwid", "ikhfa",
        "idgham", "izhar", "iqlab",
        "qalqalah", "ghunnah", "tanwin",
        "tanween", "sakinah", "sukun",
        "juz", "amma", "ayah", "allah",
        "islam", "falaq", "nas", "fil",
        "duha", "sharh", "ikhlas",
        "bismillah", "assalamualaikum"
    }

    # Words identifying the grammatical frame of
    # a sentence receive additional weight.
    ENGLISH_ANCHORS = {
        "what", "which", "why", "how", "who",
        "can", "could", "would", "should",
        "i", "my", "you", "your", "tell"
    }

    MALAY_ANCHORS = {
        "apa", "apakah", "kenapa", "mengapa",
        "bagaimana", "siapa", "boleh",
        "saya", "aku", "awak", "anda",
        "nak", "macam", "terangkan",
        "jelaskan", "tunjukkan", "ceritakan"
    }

    @staticmethod
    def tokenize(text):

        text = unicodedata.normalize(
            "NFKC",
            text
        ).casefold()

        tokens = re.findall(
            r"[^\W\d_]+",
            text,
            flags=re.UNICODE
        )

        return tokens

    def detect(
        self,
        text,
        previous_language=None
    ):

        if previous_language not in SUPPORTED_LANGUAGES:

            previous_language = None

        if not isinstance(text, str):

            raise TypeError(
                "Input must be a string."
            )

        text = text.strip()

        if not text:

            return {
                "detected_language": None,
                "status": "invalid",
                "is_mixed": False,
                "english_score": 0,
                "malay_score": 0,
                "method": "empty_input",
                "matched_en": [],
                "matched_ms": []
            }

        tokens = self.tokenize(text)

        english_score = 0
        malay_score = 0

        matched_en = []
        matched_ms = []

        # Count each marker once to reduce the
        # influence of repeated words.
        for token in set(tokens):

            if token in self.NEUTRAL_TERMS:

                continue

            if token in self.ENGLISH_MARKERS:

                weight = (
                    2
                    if token in self.ENGLISH_ANCHORS
                    else 1
                )

                english_score += weight
                matched_en.append(token)

            if token in self.MALAY_MARKERS:

                weight = (
                    2
                    if token in self.MALAY_ANCHORS
                    else 1
                )

                malay_score += weight
                matched_ms.append(token)

        is_mixed = (
            english_score > 0
            and malay_score > 0
        )

        difference = (
            english_score - malay_score
        )

        if difference > 0:

            detected_language = "en"
            status = "detected"
            method = "marker_scoring"

        elif difference < 0:

            detected_language = "ms"
            status = "detected"
            method = "marker_scoring"

        elif previous_language:

            detected_language = previous_language
            status = "context_fallback"
            method = "conversation_language"

        else:

            detected_language = None
            status = "ambiguous"
            method = "clarification_required"

        return {

            "detected_language":
                detected_language,

            "status": status,

            "is_mixed": is_mixed,

            "english_score": english_score,

            "malay_score": malay_score,

            "method": method,

            "matched_en":
                sorted(matched_en),

            "matched_ms":
                sorted(matched_ms)
        }


def get_language_name(language):

    names = {
        "en": "English",
        "ms": "Bahasa Melayu"
    }

    return names.get(
        language,
        "Unknown"
    )


def get_clarification_message():

    return (
        "Would you prefer English or "
        "Bahasa Melayu?\n"
        "Adakah anda memilih bahasa Inggeris "
        "atau Bahasa Melayu?"
    )


def get_unsupported_message(language):

    if language == "ms":

        return (
            "Saya tidak dapat mengesahkan "
            "jawapan berdasarkan sumber "
            "Juz 30 yang tersedia."
        )

    return (
        "I cannot verify an answer "
        "from the available Juz 30 sources."
    )
