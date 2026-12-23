from datetime import datetime

from config.clinic import CLINIC_TZ
from tools.utility_tools import get_current_datetime


def test_get_current_datetime():
    result = get_current_datetime.func()

    assert result["date"] == datetime.now(CLINIC_TZ).strftime("%Y-%m-%d")
    assert result["date"] in result["message"]
