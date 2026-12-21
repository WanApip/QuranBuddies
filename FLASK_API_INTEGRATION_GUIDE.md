# QuranBuddies Flask API

## Production endpoints

- `GET /` and `GET /api/health` check the Flask service.
- `GET /api/db-health` checks MySQL connectivity.
- `GET /api/quran/health` checks the verified ChromaDB collection.
- `GET /api/quran/surahs/<surah_no>/verses` returns approved Quran text.
- `POST /api/quran/search` searches verified records only.

Pending records remain in the staging/review workflow and are not returned by
the user-facing API.

## Run locally

From the project root with the project virtual environment active:

```powershell
python -m backend.app
```

Open the frontend at `http://127.0.0.1:5000/app/`. Keep the server terminal open.

## Production search request

`POST /api/quran/search`

```json
{
  "query": "Apakah yang mereka tanyakan antara satu sama lain?",
  "language": "ms",
  "top_k": 3
}
```

Allowed language values are `all`, `ar`, `en`, and `ms`. `top_k` must be an
integer from 1 to 10.

Each result includes its verse reference, source attribution, verification
status, and retrieval score. Similarity is not a measure of religious
correctness.

Do not share `.env` or database credentials.
