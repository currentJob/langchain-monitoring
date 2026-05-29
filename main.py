import argparse


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="공장 설비 실시간 모니터링 에이전트",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument(
        "--equipment-id",
        action="append",
        dest="equipment_ids",
        default=None,
        metavar="ID",
        help="모니터링할 설비 ID (여러 번 사용 가능, 웹 모드 전용)",
    )
    p.add_argument(
        "--equipment-config",
        type=str,
        default=None,
        metavar="FILE",
        help="설비 목록 JSON 파일 경로 (웹 모드 전용, 기본: equipment.json)",
    )
    p.add_argument(
        "--log-level", default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="콘솔/파일 로그 레벨",
    )
    p.add_argument(
        "--cooldown", type=int, default=None, metavar="SEC",
        help="장애 감지 후 재분석 억제 시간(초)",
    )
    p.add_argument(
        "--sensor-interval", type=float, default=None, metavar="SEC",
        help="센서 수집 주기(초)",
    )

    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--terminal", action="store_true",
        help="터미널 모드로 실행 (단일 설비)",
    )
    mode.add_argument(
        "--web", action="store_true",
        help="웹 UI 모드로 실행 (React + FastAPI, 다중 설비 지원)",
    )

    p.add_argument(
        "--host", default="127.0.0.1", metavar="HOST",
        help="웹 서버 바인드 주소 (--web 전용)",
    )
    p.add_argument(
        "--port", type=int, default=8000, metavar="PORT",
        help="웹 서버 포트 (--web 전용)",
    )
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()

    # 단일 설비 모드에서는 첫 번째 ID 사용 (기본 PRESS-01)
    equipment_id = (args.equipment_ids or ["PRESS-01"])[0]

    common = {
        "log_level":       args.log_level,
        "cooldown":        args.cooldown,
        "sensor_interval": args.sensor_interval,
    }

    if args.terminal:
        from monitoring.interface.monitor import run
        run(equipment_id=equipment_id, **common)

    elif args.web:
        from monitoring.interface.web_server import run_web
        # equipment.json 자동 탐색 (--equipment-config 미지정 시)
        import os
        config_file = args.equipment_config
        if config_file is None and os.path.exists("equipment.json"):
            config_file = "equipment.json"
        run_web(
            equipment_ids=args.equipment_ids,
            equipment_config=config_file,
            host=args.host,
            port=args.port,
            **common,
        )

    else:
        from monitoring.interface.gui import run_gui
        run_gui(equipment_id=equipment_id, **common)
