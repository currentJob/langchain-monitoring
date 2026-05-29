import random

from monitoring.settings import (
    SENSOR_CURRENT_MU,
    SENSOR_CURRENT_SIGMA,
    SENSOR_TEMP_MU,
    SENSOR_TEMP_SIGMA,
    SENSOR_VIB_MU,
    SENSOR_VIB_SIGMA,
)

def next_reading() -> tuple[float, float, float]:
    """가우시안 분포로 센서값 1회 생성. 정상 구동 범위 중심, 장애는 수분에 1회 수준."""
    temp    = round(max(40.0, min(110.0, random.gauss(SENSOR_TEMP_MU,    SENSOR_TEMP_SIGMA))),    2)
    vib     = round(max(1.0,  min(10.0,  random.gauss(SENSOR_VIB_MU,     SENSOR_VIB_SIGMA))),     2)
    current = round(max(10.0, min(60.0,  random.gauss(SENSOR_CURRENT_MU, SENSOR_CURRENT_SIGMA))), 2)
    return temp, vib, current
