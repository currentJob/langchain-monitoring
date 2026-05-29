def evaluate_sensor(value: float, warning: float, critical: float) -> str:
    """단일 센서값을 임계값과 비교해 상태 문자열 반환."""
    if value >= critical:
        return "CRITICAL"
    if value >= warning:
        return "WARNING"
    return "NORMAL"

def overall_status(*statuses: str) -> str:
    """복수 센서 상태 중 최고 위험도를 반환."""
    if "CRITICAL" in statuses:
        return "CRITICAL"
    if "WARNING" in statuses:
        return "WARNING"
    return "NORMAL"
