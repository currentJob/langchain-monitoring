import logging
import logging.handlers
import sys
from pathlib import Path

_LOG_DIR = Path("logs")


def setup_logging(level: str = "WARNING") -> None:
    """루트 로거에 핸들러를 등록한다.

    - 파일: DEBUG 이상, 10 MB 로테이팅 × 5개 보관 (logs/monitor.log)
    - 콘솔(stderr): 지정 레벨 이상 (기본 WARNING — 상태 표시줄과 충돌 없음)
    """
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    if root.handlers:
        return  # 중복 등록 방지

    _LOG_DIR.mkdir(exist_ok=True)

    fh = logging.handlers.RotatingFileHandler(
        _LOG_DIR / "monitor.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)-8s] %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))

    ch = logging.StreamHandler(stream=sys.stderr)
    ch.setLevel(getattr(logging, level.upper(), logging.WARNING))
    ch.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))

    root.addHandler(fh)
    root.addHandler(ch)
