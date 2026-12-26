from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import pytest

from app.jobs.metadata_sync import (
    MetadataSyncError,
    run_metadata_force_sync,
    run_metadata_sync,
)
from app.services.show_import import (
    ShowSyncOutcome,
    ShowSyncResult,
)


def test_metadata_sync_refreshes_all_shows() -> None:
    """Refresh every locally stored TV series."""

    first_show = SimpleNamespace(
        tmdb_id=1001,
        title="First Show",
        metadata_language="en-US",
    )
    second_show = SimpleNamespace(
        tmdb_id=1002,
        title="Second Show",
        metadata_language="pt-PT",
    )

    session_context = MagicMock()
    session_context.__enter__.return_value = MagicMock()
    session_context.__exit__.return_value = False

    tmdb_context = MagicMock()
    tmdb_context.__enter__.return_value = MagicMock()
    tmdb_context.__exit__.return_value = False

    show_repository = Mock()
    show_repository.list_all.return_value = [
        first_show,
        second_show,
    ]

    show_import_service = Mock()

    show_import_service.sync_show.side_effect = [
        ShowSyncResult(
            show=first_show,
            outcome=ShowSyncOutcome.REFRESHED,
        ),
        ShowSyncResult(
            show=second_show,
            outcome=ShowSyncOutcome.REFRESHED,
        ),
    ]

    with (
        patch(
            "app.jobs.metadata_sync.SessionLocal",
            return_value=session_context,
        ),
        patch(
            "app.jobs.metadata_sync.TMDBClient",
            return_value=tmdb_context,
        ),
        patch(
            "app.jobs.metadata_sync.ShowRepository",
            return_value=show_repository,
        ),
        patch(
            "app.jobs.metadata_sync.ShowImportService",
            return_value=show_import_service,
        ),
    ):
        result = run_metadata_sync()

    assert result == {
        "checked": 2,
        "refreshed": 2,
        "skipped": 0,
        "failed": 0,
    }

    assert show_import_service.sync_show.call_count == 2

    show_import_service.sync_show.assert_any_call(
        tmdb_id=1001,
        language="en-US",
    )
    show_import_service.sync_show.assert_any_call(
        tmdb_id=1002,
        language="pt-PT",
    )


def test_metadata_sync_counts_refreshed_and_skipped() -> None:
    """Distinguish refreshed shows from shows that did not require refresh."""

    first_show = SimpleNamespace(
        tmdb_id=1001,
        title="First Show",
        metadata_language="en-US",
    )
    second_show = SimpleNamespace(
        tmdb_id=1002,
        title="Second Show",
        metadata_language="en-US",
    )

    session_context = MagicMock()
    session_context.__enter__.return_value = MagicMock()
    session_context.__exit__.return_value = False

    tmdb_context = MagicMock()
    tmdb_context.__enter__.return_value = MagicMock()
    tmdb_context.__exit__.return_value = False

    show_repository = Mock()
    show_repository.list_all.return_value = [
        first_show,
        second_show,
    ]

    show_import_service = Mock()

    show_import_service.sync_show.side_effect = [
        ShowSyncResult(
            show=first_show,
            outcome=ShowSyncOutcome.REFRESHED,
        ),
        ShowSyncResult(
            show=second_show,
            outcome=ShowSyncOutcome.SKIPPED,
        ),
    ]

    with (
        patch(
            "app.jobs.metadata_sync.SessionLocal",
            return_value=session_context,
        ),
        patch(
            "app.jobs.metadata_sync.TMDBClient",
            return_value=tmdb_context,
        ),
        patch(
            "app.jobs.metadata_sync.ShowRepository",
            return_value=show_repository,
        ),
        patch(
            "app.jobs.metadata_sync.ShowImportService",
            return_value=show_import_service,
        ),
    ):
        result = run_metadata_sync()

    assert result == {
        "checked": 2,
        "refreshed": 1,
        "skipped": 1,
        "failed": 0,
    }


def test_metadata_sync_continues_when_one_show_fails() -> None:
    """Continue synchronizing remaining shows after an individual failure."""

    shows = [
        SimpleNamespace(
            tmdb_id=1001,
            title="First Show",
            metadata_language="en-US",
        ),
        SimpleNamespace(
            tmdb_id=1002,
            title="Broken Show",
            metadata_language="en-US",
        ),
        SimpleNamespace(
            tmdb_id=1003,
            title="Third Show",
            metadata_language="pt-PT",
        ),
    ]

    session_context = MagicMock()
    session_context.__enter__.return_value = MagicMock()
    session_context.__exit__.return_value = False

    tmdb_context = MagicMock()
    tmdb_context.__enter__.return_value = MagicMock()
    tmdb_context.__exit__.return_value = False

    show_repository = Mock()
    show_repository.list_all.return_value = shows

    show_import_service = Mock()

    def sync_show(
        *,
        tmdb_id: int,
        language: str | None = None,
    ) -> ShowSyncResult:
        if tmdb_id == 1002:
            raise RuntimeError(
                "TMDB failed for this show.",
            )

        show = next(show for show in shows if show.tmdb_id == tmdb_id)

        return ShowSyncResult(
            show=show,
            outcome=ShowSyncOutcome.REFRESHED,
        )

    show_import_service.sync_show.side_effect = sync_show

    with (
        patch(
            "app.jobs.metadata_sync.SessionLocal",
            return_value=session_context,
        ),
        patch(
            "app.jobs.metadata_sync.TMDBClient",
            return_value=tmdb_context,
        ),
        patch(
            "app.jobs.metadata_sync.ShowRepository",
            return_value=show_repository,
        ),
        patch(
            "app.jobs.metadata_sync.ShowImportService",
            return_value=show_import_service,
        ),
        pytest.raises(
            MetadataSyncError,
            match="1 failed TV series out of 3",
        ) as exc_info,
    ):
        run_metadata_sync()

    assert show_import_service.sync_show.call_count == 3

    show_import_service.sync_show.assert_any_call(
        tmdb_id=1003,
        language="pt-PT",
    )

    assert exc_info.value.result == {
        "checked": 3,
        "refreshed": 2,
        "skipped": 0,
        "failed": 1,
    }


def test_metadata_sync_reports_all_failed_shows() -> None:
    """Report the total number of failed show refreshes."""

    shows = [
        SimpleNamespace(
            tmdb_id=1001,
            title="First Show",
            metadata_language="en-US",
        ),
        SimpleNamespace(
            tmdb_id=1002,
            title="Second Show",
            metadata_language="en-US",
        ),
        SimpleNamespace(
            tmdb_id=1003,
            title="Third Show",
            metadata_language="en-US",
        ),
    ]

    session_context = MagicMock()
    session_context.__enter__.return_value = MagicMock()
    session_context.__exit__.return_value = False

    tmdb_context = MagicMock()
    tmdb_context.__enter__.return_value = MagicMock()
    tmdb_context.__exit__.return_value = False

    show_repository = Mock()
    show_repository.list_all.return_value = shows

    show_import_service = Mock()

    def sync_show(
        *,
        tmdb_id: int,
        language: str | None = None,
    ) -> ShowSyncResult:
        if tmdb_id in {
            1001,
            1003,
        }:
            raise RuntimeError(
                "Expected failure.",
            )

        return ShowSyncResult(
            show=shows[1],
            outcome=ShowSyncOutcome.REFRESHED,
        )

    show_import_service.sync_show.side_effect = sync_show

    with (
        patch(
            "app.jobs.metadata_sync.SessionLocal",
            return_value=session_context,
        ),
        patch(
            "app.jobs.metadata_sync.TMDBClient",
            return_value=tmdb_context,
        ),
        patch(
            "app.jobs.metadata_sync.ShowRepository",
            return_value=show_repository,
        ),
        patch(
            "app.jobs.metadata_sync.ShowImportService",
            return_value=show_import_service,
        ),
        pytest.raises(
            MetadataSyncError,
            match="2 failed TV series out of 3",
        ) as exc_info,
    ):
        run_metadata_sync()

    assert show_import_service.sync_show.call_count == 3

    assert exc_info.value.result == {
        "checked": 3,
        "refreshed": 1,
        "skipped": 0,
        "failed": 2,
    }


def test_metadata_sync_succeeds_when_database_has_no_shows() -> None:
    """Complete successfully when no TV series exist locally."""

    session_context = MagicMock()
    session_context.__enter__.return_value = MagicMock()
    session_context.__exit__.return_value = False

    tmdb_context = MagicMock()
    tmdb_context.__enter__.return_value = MagicMock()
    tmdb_context.__exit__.return_value = False

    show_repository = Mock()
    show_repository.list_all.return_value = []

    show_import_service = Mock()

    with (
        patch(
            "app.jobs.metadata_sync.SessionLocal",
            return_value=session_context,
        ),
        patch(
            "app.jobs.metadata_sync.TMDBClient",
            return_value=tmdb_context,
        ),
        patch(
            "app.jobs.metadata_sync.ShowRepository",
            return_value=show_repository,
        ),
        patch(
            "app.jobs.metadata_sync.ShowImportService",
            return_value=show_import_service,
        ),
    ):
        result = run_metadata_sync()

    assert result == {
        "checked": 0,
        "refreshed": 0,
        "skipped": 0,
        "failed": 0,
    }

    show_import_service.sync_show.assert_not_called()


def test_metadata_sync_preserves_each_show_metadata_language() -> None:
    """Synchronize each show using its stored metadata language."""

    show = SimpleNamespace(
        tmdb_id=95396,
        title="Severance",
        metadata_language="pt-PT",
    )

    session_context = MagicMock()
    session_context.__enter__.return_value = MagicMock()
    session_context.__exit__.return_value = False

    tmdb_context = MagicMock()
    tmdb_context.__enter__.return_value = MagicMock()
    tmdb_context.__exit__.return_value = False

    show_repository = Mock()
    show_repository.list_all.return_value = [
        show,
    ]

    show_import_service = Mock()

    show_import_service.sync_show.return_value = ShowSyncResult(
        show=show,
        outcome=ShowSyncOutcome.REFRESHED,
    )

    with (
        patch(
            "app.jobs.metadata_sync.SessionLocal",
            return_value=session_context,
        ),
        patch(
            "app.jobs.metadata_sync.TMDBClient",
            return_value=tmdb_context,
        ),
        patch(
            "app.jobs.metadata_sync.ShowRepository",
            return_value=show_repository,
        ),
        patch(
            "app.jobs.metadata_sync.ShowImportService",
            return_value=show_import_service,
        ),
    ):
        result = run_metadata_sync()

    assert result == {
        "checked": 1,
        "refreshed": 1,
        "skipped": 0,
        "failed": 0,
    }

    show_import_service.sync_show.assert_called_once_with(
        tmdb_id=95396,
        language="pt-PT",
    )


def test_metadata_force_sync_refreshes_show_and_all_seasons() -> None:
    """Force-refresh Show metadata and every locally stored Season."""

    show = SimpleNamespace(
        id="show-id",
        tmdb_id=1001,
        title="Test Show",
        metadata_language="en-US",
    )

    first_season = SimpleNamespace(
        id="season-1",
    )
    second_season = SimpleNamespace(
        id="season-2",
    )

    session_context = MagicMock()
    session_context.__enter__.return_value = MagicMock()
    session_context.__exit__.return_value = False

    tmdb_context = MagicMock()
    tmdb_context.__enter__.return_value = MagicMock()
    tmdb_context.__exit__.return_value = False

    show_repository = Mock()
    show_repository.list_all.return_value = [show]

    season_repository = Mock()
    season_repository.list_by_show_id.return_value = [
        first_season,
        second_season,
    ]

    episode_repository = Mock()

    show_import_service = Mock()
    show_import_service.refresh_show.return_value = show

    episode_sync_service = Mock()
    episode_sync_service.sync.side_effect = [
        [SimpleNamespace(), SimpleNamespace()],
        [SimpleNamespace()],
    ]

    with (
        patch(
            "app.jobs.metadata_sync.SessionLocal",
            return_value=session_context,
        ),
        patch(
            "app.jobs.metadata_sync.TMDBClient",
            return_value=tmdb_context,
        ),
        patch(
            "app.jobs.metadata_sync.ShowRepository",
            return_value=show_repository,
        ),
        patch(
            "app.jobs.metadata_sync.SeasonRepository",
            return_value=season_repository,
        ),
        patch(
            "app.jobs.metadata_sync.EpisodeRepository",
            return_value=episode_repository,
        ),
        patch(
            "app.jobs.metadata_sync.ShowImportService",
            return_value=show_import_service,
        ),
        patch(
            "app.jobs.metadata_sync.SeasonEpisodeSyncService",
            return_value=episode_sync_service,
        ),
    ):
        result = run_metadata_force_sync()

    assert result == {
        "checked": 1,
        "refreshed": 1,
        "skipped": 0,
        "failed": 0,
        "seasons_synced": 2,
        "episodes_refreshed": 3,
    }

    show_import_service.refresh_show.assert_called_once_with(
        tmdb_id=1001,
        language="en-US",
    )

    season_repository.list_by_show_id.assert_called_once_with(
        "show-id",
    )

    episode_sync_service.sync.assert_any_call(
        season_id="season-1",
        language="en-US",
        force_refresh=True,
    )

    episode_sync_service.sync.assert_any_call(
        season_id="season-2",
        language="en-US",
        force_refresh=True,
    )


@pytest.mark.parametrize(
    ("failure_stage", "expected_seasons", "expected_episodes"),
    [
        ("show", 1, 1),
        ("season", 2, 3),
        ("missing_season", 2, 3),
    ],
)
def test_metadata_force_sync_counts_partial_failures(
    failure_stage: str,
    expected_seasons: int,
    expected_episodes: int,
) -> None:
    """Count each show once while preserving completed synchronization work."""

    first_show = SimpleNamespace(
        id="show-1",
        tmdb_id=1001,
        title="First Show",
        metadata_language="en-US",
    )

    second_show = SimpleNamespace(
        id="show-2",
        tmdb_id=1002,
        title="Second Show",
        metadata_language="pt-PT",
    )

    session_context = MagicMock()
    session_context.__enter__.return_value = MagicMock()
    session_context.__exit__.return_value = False

    tmdb_context = MagicMock()
    tmdb_context.__enter__.return_value = MagicMock()
    tmdb_context.__exit__.return_value = False

    show_repository = Mock()
    show_repository.list_all.return_value = [
        first_show,
        second_show,
    ]

    season_repository = Mock()

    def list_seasons(show_id: str) -> list[SimpleNamespace]:
        if show_id == "show-1":
            return [
                SimpleNamespace(id="season-1"),
                SimpleNamespace(id="season-2"),
            ]

        return [
            SimpleNamespace(id="season-3"),
        ]

    season_repository.list_by_show_id.side_effect = list_seasons

    show_import_service = Mock()

    def refresh_show(
        *,
        tmdb_id: int,
        language: str | None = None,
    ) -> SimpleNamespace:
        if tmdb_id == 1001:
            if failure_stage == "show":
                raise RuntimeError("Show metadata refresh failed.")

            return first_show

        return second_show

    show_import_service.refresh_show.side_effect = refresh_show

    episode_sync_service = Mock()

    def sync_season(
        *,
        season_id: str,
        language: str | None = None,
        force_refresh: bool = False,
    ) -> list[SimpleNamespace] | None:
        assert force_refresh is True

        if season_id == "season-1":
            return [
                SimpleNamespace(),
                SimpleNamespace(),
            ]

        if season_id == "season-2":
            if failure_stage == "missing_season":
                return None

            raise RuntimeError("Season metadata refresh failed.")

        return [SimpleNamespace()]

    episode_sync_service.sync.side_effect = sync_season

    with (
        patch(
            "app.jobs.metadata_sync.SessionLocal",
            return_value=session_context,
        ),
        patch(
            "app.jobs.metadata_sync.TMDBClient",
            return_value=tmdb_context,
        ),
        patch(
            "app.jobs.metadata_sync.ShowRepository",
            return_value=show_repository,
        ),
        patch(
            "app.jobs.metadata_sync.SeasonRepository",
            return_value=season_repository,
        ),
        patch(
            "app.jobs.metadata_sync.ShowImportService",
            return_value=show_import_service,
        ),
        patch(
            "app.jobs.metadata_sync.SeasonEpisodeSyncService",
            return_value=episode_sync_service,
        ),
        pytest.raises(
            MetadataSyncError,
            match="1 failed TV series out of 2",
        ) as exc_info,
    ):
        run_metadata_force_sync()

    result = exc_info.value.result

    assert result == {
        "checked": 2,
        "refreshed": 1,
        "skipped": 0,
        "failed": 1,
        "seasons_synced": expected_seasons,
        "episodes_refreshed": expected_episodes,
    }

    assert show_import_service.refresh_show.call_count == 2

    show_import_service.refresh_show.assert_any_call(
        tmdb_id=1002,
        language="pt-PT",
    )

    episode_sync_service.sync.assert_any_call(
        season_id="season-3",
        language="pt-PT",
        force_refresh=True,
    )
