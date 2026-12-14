# Verified `google-genai==3.9.0` SDK Contract

Inspected directly from `backend/.venv` (`google-genai==3.9.0`).

## Client Initialization
```python
from google import genai
from google.genai import types

client = genai.Client(
    api_key=api_key,
    http_options={"api_version": "v1beta"},
)
```

## 1. LLM & VLM (`gemini-4-hydrogen`)
```python
resp = client.models.generate_content(
    model="gemini-4-hydrogen",
    contents=[
        types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
        "Question or prompt",
    ],
    config=types.GenerateContentConfig(
        system_instruction=system_prompt,
        temperature=0.2,
    ),
)
text = resp.text or ""
```
For structured JSON output: pass `response_mime_type="application/json"` and `response_json_schema=schema` (or `response_schema`) in `GenerateContentConfig`.

## 2. Embedding (`gemini-embedding-2`, `output_dimensionality=768`)
Verified `EmbedContentConfig` fields: `task_type`, `title`, `output_dimensionality`, `mime_type`, `auto_truncate`.
```python
resp = client.models.embed_content(
    model="gemini-embedding-2",
    contents=texts,
    config=types.EmbedContentConfig(output_dimensionality=768),
)
vectors = [list(e.values) for e in resp.embeddings]
```

## 3. ASR (`gemini-transcribe-1`)
Verified `client.interactions.create(...)` signature exists on `google-genai==3.9.0`.
```python
audio_file = client.files.upload(file=str(audio_path))
resp = client.interactions.create(
    model="gemini-transcribe-1",
    input=[{"type": "audio", "uri": audio_file.uri, "mime_type": audio_file.mime_type}],
    generation_config={
        "transcription_config": {
            "mode": {
                "type": "verbatim",
                "timestamp_granularities": ["word"],
            }
        }
    },
)
```
Note: Live probe on 2026-12-15 confirmed `gemini-4-hydrogen`, `gemini-embedding-2`, and `gemini-transcribe-1` endpoints are reachable and authenticated with `GEMINI_API_KEY`, returning `402 RESOURCE_EXHAUSTED` when prepayment credits are depleted. Always surface 402/auth errors clearly rather than swallowing them.
