import pytest

from app.assistant.intents import detect_intent, fallback_youtube_query


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Hi Alexa, how are you?", "chat"),
        ("Give me a tip for staying focused", "chat"),
        ("kal 10 baje research paper karna hai", "create_task"),
        ("Remind me to call Ali tomorrow at 5pm", "create_task"),
        ("mujhe sham 6 baje gym yaad dilana", "create_task"),
        ("I have a meeting on friday at 3pm", "create_task"),
        ("aaj kya karna hai?", "list_tasks"),
        ("what are my tasks for tomorrow", "list_tasks"),
        ("show my schedule", "list_tasks"),
        ("kal ke kaam batao", "list_tasks"),
        ("add to my tasks: buy milk", "create_task"),
        ("youtube pe lofi music chalao", "youtube_play"),
        ("youtube pe atif aslam ke songs search karo", "youtube_search"),
        ("arijit singh ka gaana chalao", "youtube_play"),
        ("awaz kam karo", "media"),
        ("teesra wala chala do", "chat"),  # no list on screen
        ("play arijit singh songs on YouTube", "youtube_play"),
        ("open gmail", "open_website"),
        ("linkedin kholo", "open_website"),
        ("open github.com/ahsantayyab", "open_website"),
    ],
)
def test_detect_intent(text: str, kind: str) -> None:
    assert detect_intent(text).kind == kind


def test_list_scope() -> None:
    assert detect_intent("aaj kya karna hai?").scope == "today"
    assert detect_intent("what are my tasks for tomorrow").scope == "tomorrow"
    assert detect_intent("show my schedule").scope == "upcoming"


def test_known_site_url() -> None:
    intent = detect_intent("open gmail")
    assert intent.site_url == "https://mail.google.com"
    assert detect_intent("open github.com/ahsantayyab").site_url == "https://github.com/ahsantayyab"


def test_fallback_youtube_query() -> None:
    assert fallback_youtube_query("youtube pe lofi music chalao") == "lofi music"
    assert fallback_youtube_query("play arijit singh songs on YouTube") == "arijit singh songs"


def test_model_output_is_cleaned() -> None:
    """Regression: qwen3:1.7b returned these for real messages."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.assistant.service import clean_task_title
    from app.assistant.timeparse import parse_when

    text = "2 minute baad paani peena hai"
    spans = parse_when(text, datetime(2026, 12, 12, 15, 0, tzinfo=ZoneInfo("Asia/Karachi"))).spans
    assert clean_task_title("2 minute paani peena hai", text, spans) == "Paani peena hai"
    assert clean_task_title("Call Ali", "kal 5 baje call ali", [(0, 11)]) == "Call Ali"
    assert fallback_youtube_query("lofi study music chalao") == "lofi study music"
