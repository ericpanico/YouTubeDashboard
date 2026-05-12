import pytest

from ..app.config import ConfigError, resolve_channel_inputs


class FakeRequest:
    def __init__(self, response):
        self.response = response

    def execute(self):
        return self.response


class FakeChannelsResource:
    def __init__(self):
        self.calls = []
        self.ids = {
            "UC12345678901234567890": "Raw ID Channel",
            "UCabcdefghijklmnopqrst": "URL Channel",
        }
        self.handles = {
            "@GoogleDevelopers": ("UC_x5XG1OV2P6uZZ5FSM9Ttw", "Google for Developers"),
            "@OpenAI": ("UCXZCJLdBC09xxGZ6gcdrc6A", "OpenAI"),
        }

    def list(self, **kwargs):
        self.calls.append(kwargs)
        if "id" in kwargs:
            items = [
                {"id": channel_id, "snippet": {"title": self.ids[channel_id]}}
                for channel_id in kwargs["id"].split(",")
                if channel_id in self.ids
            ]
            return FakeRequest({"items": items})

        if "forHandle" in kwargs:
            channel = self.handles.get(kwargs["forHandle"])
            if not channel:
                return FakeRequest({"items": []})
            channel_id, title = channel
            return FakeRequest({"items": [{"id": channel_id, "snippet": {"title": title}}]})

        return FakeRequest({"items": []})


class FakeYouTubeService:
    def __init__(self):
        self.channels_resource = FakeChannelsResource()

    def channels(self):
        return self.channels_resource


def test_resolve_channel_inputs_accepts_ids_urls_and_handles():
    service = FakeYouTubeService()

    resolutions = resolve_channel_inputs(
        service,
        [
            "UC12345678901234567890",
            "https://www.youtube.com/channel/UCabcdefghijklmnopqrst",
            "@GoogleDevelopers",
            "https://www.youtube.com/@OpenAI",
        ],
    )

    assert [(item.channel_id, item.name) for item in resolutions] == [
        ("UC12345678901234567890", "Raw ID Channel"),
        ("UCabcdefghijklmnopqrst", "URL Channel"),
        ("UC_x5XG1OV2P6uZZ5FSM9Ttw", "Google for Developers"),
        ("UCXZCJLdBC09xxGZ6gcdrc6A", "OpenAI"),
    ]
    assert all("id" in call or "forHandle" in call for call in service.channels_resource.calls)


def test_resolve_channel_inputs_reports_line_specific_errors():
    service = FakeYouTubeService()

    with pytest.raises(ConfigError) as exc_info:
        resolve_channel_inputs(
            service,
            [
                "not a channel",
                "@MissingHandle",
                "https://www.youtube.com/channel/UCdoesnotexist000000000",
            ],
        )

    message = str(exc_info.value)
    assert "Line 1 (not a channel)" in message
    assert "Line 2 (@MissingHandle)" in message
    assert "Line 3 (https://www.youtube.com/channel/UCdoesnotexist000000000)" in message
