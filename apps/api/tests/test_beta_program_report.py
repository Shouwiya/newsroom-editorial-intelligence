from datetime import date

import pytest

from app.services.beta_program_report import (
    build_beta_program_report,
    eligibility,
    episode_date_from_title,
)


@pytest.mark.parametrize("title", ["Show | 20 June 2024", "Show | 20th Jun 2024", "2024-06-20"])
def test_explicit_episode_dates(title):
    assert episode_date_from_title(title)[0] == date(2024, 6, 20)


@pytest.mark.parametrize(
    "title", ["Full Program", "20 June 24", "31 June 2024", "20 June 2024 vs 19 June 2024"]
)
def test_no_guessed_dates(title):
    assert episode_date_from_title(title)[0] is None


@pytest.mark.parametrize(
    "duration,kind", [(45, "full_program"), (None, "clip"), (4000, "clip"), (2400, "unknown")]
)
def test_duration_never_proves_classification(duration, kind):
    assert eligibility("Show | 20 June 2024", duration, kind)[0] is False


def test_reference_structure_and_missing_parent_without_real_data():
    report = build_beta_program_report()
    assert report["synthetic"]
    assert [slot["label"] for slot in report["slots"]] == ["7PM", "8PM", "10PM"]
    for slot in report["slots"]:
        assert len(slot["columns"]) == 5
        for column in slot["columns"]:
            rows = column["clips"] + column["full"] + column["review"]
            assert column["channel"].startswith("SYNTHETIC ")
            assert all(row["synthetic"] and row["id"].startswith("fixture-") for row in rows)
            assert len({row["id"] for row in rows}) == len(rows)
            included = column["clips"] + column["full"]
            assert column["total_views"] == (
                sum(row["views"] for row in included) if included else None
            )
            assert all(not row["included"] for row in column["review"])
    dunya = report["slots"][0]["columns"][4]
    assert dunya["clips"] and not dunya["full"]
    assert dunya["full_views"] is None
    assert dunya["state"] == "Clips only; full not observed"
    samaa = report["slots"][0]["columns"][3]
    assert samaa["total_views"] is None
    duplicate = report["slots"][2]["columns"][2]
    assert not duplicate["full"]
    assert sum("Multiple full" in row["reason"] for row in duplicate["review"]) == 2
    # After-midnight publication retains the explicit episode date, not upload date.
    gnn_full = report["slots"][0]["columns"][0]["full"][0]
    assert gnn_full["episode_date"] == "2024-06-20"
    assert gnn_full["published_at"].startswith("2024-06-20T19:50")  # 00:50 PKT next day.
    assert any(
        "duration band" in row["reason"] for row in report["slots"][1]["columns"][0]["review"]
    )
    assert any(
        "another episode" in row["reason"] for row in report["slots"][2]["columns"][1]["review"]
    )
