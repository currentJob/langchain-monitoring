import os
import platform
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Preformatted, SimpleDocTemplate

class PDFRenderer:
    """OS별 한글 폰트를 자동 탐색해 PDF를 생성하는 렌더러."""

    _FONT_CANDIDATES: dict[str, list[str]] = {
        "Windows": [
            "C:/Windows/Fonts/malgun.ttf",
            "C:/Windows/Fonts/gulim.ttc",
        ],
        "Darwin": [
            "/System/Library/Fonts/AppleGothic.ttf",
        ],
        "Linux": [
            "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
            "/usr/share/fonts/nanum/NanumGothic.ttf",
        ],
    }

    def save(self, content: str, equipment_id: str) -> str:
        font_name = self._register_korean_font()
        filename = (
            f"report_{equipment_id}_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
        )

        doc = SimpleDocTemplate(filename, pagesize=A4)
        styles = getSampleStyleSheet()
        styles["BodyText"].fontName = font_name
        styles["BodyText"].fontSize = 10
        styles["BodyText"].leading  = 16

        doc.build([Preformatted(content, styles["BodyText"])])
        return filename

    def _register_korean_font(self) -> str:
        for path in self._FONT_CANDIDATES.get(platform.system(), []):
            if os.path.exists(path):
                try:
                    pdfmetrics.registerFont(TTFont("KorFont", path))
                    return "KorFont"
                except Exception:
                    continue
        return "Helvetica"
