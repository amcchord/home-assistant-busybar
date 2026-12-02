"""Tests for coordinator command helpers that protect device resources."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from busylib.exceptions import BusyBarAPIError

from custom_components.busybar_playground.const import APPLICATION_NAME
from custom_components.busybar_playground.coordinator import (
    BusyBarCoordinator,
    merge_elements,
)


def _bare_coordinator() -> BusyBarCoordinator:
    coordinator = BusyBarCoordinator.__new__(BusyBarCoordinator)
    coordinator.api = MagicMock()
    coordinator.api.assets_upload = AsyncMock(return_value=object())
    coordinator.api.assets_delete = AsyncMock(return_value=object())
    coordinator._asset_digests = {}
    return coordinator


async def test_identical_assets_are_uploaded_once_until_cleanup() -> None:
    """Hash caching saves flash writes and cleanup resets the cache."""
    coordinator = _bare_coordinator()
    await coordinator.async_upload_asset("same.png", b"pixels")
    await coordinator.async_upload_asset("same.png", b"pixels")
    coordinator.api.assets_upload.assert_awaited_once()

    await coordinator.async_delete_assets()
    assert coordinator._asset_digests == {}
    await coordinator.async_upload_asset("same.png", b"pixels")
    assert coordinator.api.assets_upload.await_count == 2


async def test_household_preset_delegates_safe_defaults() -> None:
    """Preset names resolve before an animation task is started."""
    coordinator = _bare_coordinator()
    coordinator.async_start_effect = AsyncMock()
    await coordinator.async_play_preset("package_delivered", message="AT THE DOOR")
    coordinator.async_start_effect.assert_awaited_once_with(
        "package_drop",
        color="#F59E0BFF",
        message="AT THE DOOR",
        duration=9,
        priority=65,
    )


async def test_pairing_qr_uses_owned_asset_and_rear_screen() -> None:
    """Pairing shows the returned code without exposing it outside the LAN."""
    coordinator = _bare_coordinator()
    coordinator.hass = MagicMock()
    coordinator.api.smart_home_pairing_start = AsyncMock(
        return_value=SimpleNamespace(qr_code="MT:LOCAL", manual_code=None)
    )
    coordinator.async_upload_asset = AsyncMock()
    coordinator.async_show_asset = AsyncMock()
    with patch(
        "custom_components.busybar_playground.media.async_qr_png",
        AsyncMock(return_value=("pairing.png", b"png")),
    ):
        await coordinator.async_start_smart_home_pairing()
    coordinator.async_upload_asset.assert_awaited_once_with("pairing.png", b"png")
    coordinator.async_show_asset.assert_awaited_once_with(
        "pairing.png",
        display="back",
        duration=900,
        priority=80,
        layer_id="smart-home-pairing",
    )


async def test_stopping_finished_audio_is_idempotent() -> None:
    """A clip ending between UI state and Stop is not a user-facing failure."""
    coordinator = _bare_coordinator()
    coordinator.api.audio_stop = AsyncMock(
        side_effect=BusyBarAPIError(
            "No audio is playing",
            status_code=410,
        )
    )
    await coordinator.async_stop_sound()


def _element(element_id: str, kind: str = "rectangle") -> dict[str, str]:
    return {"id": element_id, "type": kind}


def test_unchanged_frames_are_drawn_without_clearing() -> None:
    """Animation frames reuse element ids, so no clear (and no flicker)."""
    frame = [_element("background"), _element("message", "text")]
    drawn = {("front", "background"): "rectangle", ("front", "message"): "text"}
    assert merge_elements(None, frame) == (frame, True)
    assert merge_elements(drawn, frame) == (frame, False)


def test_vanished_rectangles_are_blanked_and_other_elements_cleared() -> None:
    """Stale rectangles become transparent; stale text needs a real clear."""
    frame = [_element("background")]
    elements, clear = merge_elements({("front", "spark-1"): "rectangle"}, frame)
    assert not clear
    assert elements[0]["id"] == "spark-1"
    assert elements[0]["fill_colors"] == ["#00000000"]
    assert elements[1:] == frame
    assert merge_elements({("front", "message"): "text"}, frame) == (frame, True)


async def test_clearing_is_scoped_and_tolerates_an_empty_display() -> None:
    """Only Home Assistant content is cleared; nothing to clear is fine."""
    coordinator = _bare_coordinator()
    coordinator.api.display_clear = AsyncMock(
        side_effect=BusyBarAPIError(
            "this application_name is currently not displaying anything",
            status_code=400,
        )
    )
    await coordinator._async_clear_owned()
    coordinator.api.display_clear.assert_awaited_once_with(
        application_name=APPLICATION_NAME
    )
