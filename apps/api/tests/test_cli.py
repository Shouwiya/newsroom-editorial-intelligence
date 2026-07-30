from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app import cli
from app.enums import JobStatus, Provenance
from app.models import Channel

from .conftest import AppHarness, create_organization


def test_collect_cli_skips_manual_only_channels_and_continues(
    harness: AppHarness,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with harness.session() as session:
        organization = create_organization(session, slug="cli-collection")
        public = Channel(
            organization_id=organization.id,
            youtube_channel_id="UC_CLI_PUBLIC",
            name="Public CLI channel",
            provenance=Provenance.YOUTUBE_PUBLIC,
        )
        manual = Channel(
            organization_id=organization.id,
            youtube_channel_id="CLI_MANUAL",
            name="Manual CLI channel",
            provenance=Provenance.MANUAL,
        )
        session.add_all([public, manual])
        session.commit()
        public_id = public.id

    collected: list[str] = []

    async def fake_collect(_session, *, channel, **_kwargs):
        collected.append(channel.id)
        return SimpleNamespace(id="job-cli-public", status=JobStatus.SUCCEEDED)

    monkeypatch.setattr(cli, "get_settings", lambda: harness.settings)
    monkeypatch.setattr(cli, "provider_for", lambda **_kwargs: object())
    monkeypatch.setattr(cli, "collect_channel", fake_collect)

    asyncio.run(cli._collect_channels(harness.database, priority=None))

    assert collected == [public_id]
    output = capsys.readouterr().out
    assert "Public CLI channel: succeeded" in output
    assert "Manual CLI channel" not in output
