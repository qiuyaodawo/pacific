from types import SimpleNamespace
from uuid import uuid4

from app.providers.asr.google_genai_asr import _extract_segments_from_interaction


def test_extract_segments_from_live_steps_word_info() -> None:
    media_id = uuid4()
    resp = SimpleNamespace(
        output_text="还记得, 我装了一个软件叫做ICQ。",
        steps=[
            SimpleNamespace(
                content=[
                    SimpleNamespace(
                        text="还记得, 我装了一个软件叫做ICQ。",
                        annotations=[
                            SimpleNamespace(type="word_info", text="还", start_offset="0.160s", end_offset="0.400s"),
                            SimpleNamespace(type="word_info", text="记", start_offset="0.400s", end_offset="0.520s"),
                            SimpleNamespace(type="word_info", text="得,", start_offset="0.520s", end_offset="0.720s"),
                            SimpleNamespace(type="word_info", text="ICQ", start_offset="1s", end_offset="1.450s"),
                            SimpleNamespace(type="word_info", text="。", start_offset="1.450s", end_offset="1.500s"),
                        ],
                    )
                ]
            )
        ],
    )
    segs = _extract_segments_from_interaction(resp, media_id=media_id, offset_ms=60000)
    assert len(segs) == 1
    assert segs[0].start_ms == 60160
    assert segs[0].end_ms == 61500
    assert segs[0].content == "还记得, ICQ。"
