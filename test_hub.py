"""Tests for Meowgate hub."""
from unittest.mock import MagicMock, patch

import pytest

from homeassistant.core import HomeAssistant

# Fix import path for custom_components
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from custom_components.meowgate.hub import _calculate_median, MeowgateHub, MATCH_TOLERANCE_MS


def test_calculate_median():
    """Test median calculation."""
    assert _calculate_median([]) is None
    assert _calculate_median([1000, 2000, 3000]) == 2000.0
    assert _calculate_median([500, 1500]) == 1000.0
    assert _calculate_median([500, 1500, 10000]) == 1500.0


@pytest.mark.asyncio
async def test_process_door_event_exact_match():
    """Test processing door event with exact match."""
    hass = MagicMock(spec=HomeAssistant)
    hass.data = {}
    hass.config = MagicMock()
    hass.config.config_dir = "/tmp"
    config_entry = MagicMock()
    config_entry.data = {
        "door_sensor": "binary_sensor.door",
        "min_duration": 500,
        "cats": ["Winston"]
    }
    
    hub = MeowgateHub(hass, config_entry)
    hub._data = {
        "Winston": {
            "in_durations": [5000, 6000], # avg: 5500
            "out_durations": [3000, 4000], # avg: 3500
            "state": "unknown",
            "passes_today": 0,
        }
    }
    
    with patch.object(hub, "assign_pass") as mock_assign:
        # 5500 ms -> should match "in" for Winston
        await hub._process_door_event(5500)
        mock_assign.assert_called_once_with("Winston", "in", 5500, auto_detected=True)

@pytest.mark.asyncio
async def test_process_door_event_unassigned_due_to_tolerance():
    """Test processing door event that fails tolerance."""
    hass = MagicMock(spec=HomeAssistant)
    hass.data = {}
    hass.config = MagicMock()
    hass.config.config_dir = "/tmp"
    config_entry = MagicMock()
    config_entry.data = {
        "door_sensor": "binary_sensor.door",
        "min_duration": 500,
        "cats": ["Winston"]
    }
    
    hub = MeowgateHub(hass, config_entry)
    hub._data = {
        "Winston": {
            "in_durations": [5000, 6000], # avg: 5500
            "out_durations": [3000, 4000], # avg: 3500
            "state": "unknown",
            "passes_today": 0,
        }
    }
    
    with patch.object(hub, "assign_pass") as mock_assign:
        # Event is 10000 ms, avg is 5500 and 3500. Difference > MATCH_TOLERANCE_MS
        await hub._process_door_event(10000)
        mock_assign.assert_not_called()
        assert hub._last_unassigned_duration_ms == 10000
