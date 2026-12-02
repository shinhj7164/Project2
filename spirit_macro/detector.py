"""다른 유저 감지 판정.

모드
  color    : 영역 안에서 지정 색과 일치하는 픽셀 수 >= 최소 픽셀 수
  template : templates/ 폴더의 이미지가 영역 안에서 발견된 개수 >= 최소 매칭 수
  both     : 둘 중 하나라도 감지되면 감지
"""
from __future__ import annotations

import glob
import os

import cv2
import numpy as np

MODES = ("color", "template", "both")


def count_matching(img_rgb: np.ndarray, color, tol: int) -> int:
    """RGB 각 채널 차이가 tol 이하인 픽셀 수."""
    diff = np.abs(img_rgb.astype(np.int16) - np.asarray(color, dtype=np.int16))
    return int(np.count_nonzero(np.all(diff <= tol, axis=-1)))


# cv2.imread/imwrite 는 Windows 에서 한글 경로를 못 읽어서 numpy 로 우회
def imread_gray(path: str) -> np.ndarray | None:
    data = np.fromfile(path, dtype=np.uint8)
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)


def imwrite_rgb(path: str, img_rgb: np.ndarray) -> bool:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    ok, buf = cv2.imencode(".png", cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR))
    if ok:
        buf.tofile(path)
    return ok


MIN_TEMPLATE_STD = 4.0  # 이보다 밋밋한(거의 단색) 템플릿은 어디에나 1.0 으로 매칭되므로 제외


def scan_templates(folder: str) -> tuple[list[tuple[str, np.ndarray]], list[str]]:
    """(사용할 템플릿, 제외된 파일 이름). 너무 작거나 거의 단색인 이미지는 제외."""
    ok, skipped = [], []
    for path in sorted(glob.glob(os.path.join(folder, "*.png"))):
        name = os.path.basename(path)
        img = imread_gray(path)
        if img is None or img.shape[0] < 3 or img.shape[1] < 3 or float(img.std()) < MIN_TEMPLATE_STD:
            skipped.append(name)
        else:
            ok.append((name, img))
    return ok, skipped


def load_templates(folder: str) -> list[tuple[str, np.ndarray]]:
    return scan_templates(folder)[0]


def find_template(gray: np.ndarray, tpl: np.ndarray, threshold: float,
                  max_hits: int = 20) -> tuple[list[tuple[float, int, int]], float]:
    """gray 안에서 tpl 이 threshold 이상으로 맞는 위치들(겹치는 결과는 하나로)과 최고 점수."""
    th, tw = tpl.shape[:2]
    if gray.shape[0] < th or gray.shape[1] < tw:
        return [], 0.0
    res = cv2.matchTemplate(gray, tpl, cv2.TM_CCOEFF_NORMED)
    res = np.nan_to_num(res, nan=0.0)  # 단색 템플릿은 NaN 이 나옴
    best = float(res.max())
    hits = []
    for _ in range(max_hits):
        _, score, _, (x, y) = cv2.minMaxLoc(res)
        if score < threshold:
            break
        hits.append((float(score), int(x), int(y)))
        # 찾은 자리 주변을 지워서 같은 대상을 중복으로 세지 않게
        res[max(0, y - th // 2): y + th // 2 + 1, max(0, x - tw // 2): x + tw // 2 + 1] = -1
    return hits, best


class Detector:
    def __init__(self, cfg):
        self.mode = cfg.watch_mode if cfg.watch_mode in MODES else "color"
        self.color = list(cfg.watch_color)
        self.tol = int(cfg.watch_tolerance)
        self.min_pixels = max(1, int(cfg.watch_min_pixels))
        self.threshold = float(cfg.template_threshold)
        self.min_matches = max(1, int(cfg.template_min_matches))
        self.templates, self.skipped = (scan_templates(cfg.template_dir)
                                        if self.uses_template else ([], []))

    @property
    def uses_color(self) -> bool:
        return self.mode in ("color", "both")

    @property
    def uses_template(self) -> bool:
        return self.mode in ("template", "both")

    def check(self, img_rgb: np.ndarray) -> tuple[bool, str, list]:
        """(감지 여부, 설명, 템플릿 매칭 박스 [(x, y, w, h, score)])"""
        hit = False
        parts = []
        boxes = []
        if self.uses_color:
            n = count_matching(img_rgb, self.color, self.tol)
            c_hit = n >= self.min_pixels
            hit |= c_hit
            parts.append(f"색 {n}px{'✓' if c_hit else ''}")
        if self.uses_template:
            if not self.templates:
                parts.append("템플릿 없음")
            else:
                gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)
                best = 0.0
                for _, tpl in self.templates:
                    th, tw = tpl.shape[:2]
                    hits, tpl_best = find_template(gray, tpl, self.threshold)
                    best = max(best, tpl_best)
                    for score, x, y in hits:
                        boxes.append((x, y, tw, th, score))
                t_hit = len(boxes) >= self.min_matches
                hit |= t_hit
                parts.append(f"템플릿 {len(boxes)}개(최고 {best:.2f}){'✓' if t_hit else ''}")
        return hit, " / ".join(parts), boxes


def draw_boxes(img_rgb: np.ndarray, boxes) -> np.ndarray:
    out = img_rgb.copy()
    for x, y, w, h, _ in boxes:
        cv2.rectangle(out, (x, y), (x + w - 1, y + h - 1), (62, 123, 250), 2)
    return out
