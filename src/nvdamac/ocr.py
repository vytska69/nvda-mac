"""Text recognition (NVDA's Windows OCR and the nvda-ocr add-on), with Apple's Vision framework.

Recognises the text in the navigator object's rectangle (or the focused window) and returns its
lines, which the screen reader shows as a browse-mode document to read with the arrows, as NVDA does
with its OCR result.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

log = logging.getLogger(__name__)


def element_frame(element: Any) -> Optional[tuple[float, float, float, float]]:
    """(x, y, width, height) on screen, from AXPosition and AXSize."""
    import ApplicationServices as AS
    pos, size = element.get("AXPosition"), element.get("AXSize")
    if pos is None or size is None:
        return None
    ok, point = AS.AXValueGetValue(pos, AS.kAXValueCGPointType, None)
    ok2, extent = AS.AXValueGetValue(size, AS.kAXValueCGSizeType, None)
    if not (ok and ok2):
        return None
    return point.x, point.y, extent.width, extent.height


def recognize(frame: tuple[float, float, float, float], languages: Optional[list[str]] = None) -> list[str]:
    """Lines of text recognised on screen in the rectangle, top to bottom."""
    import Quartz as Q
    import Vision

    x, y, w, h = frame
    image = Q.CGWindowListCreateImage(Q.CGRectMake(x, y, w, h), Q.kCGWindowListOptionOnScreenOnly,
                                      Q.kCGNullWindowID, Q.kCGWindowImageDefault)
    if image is None:
        raise PermissionError("no screen image: allow Screen Recording for NVDA for Mac")
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setUsesLanguageCorrection_(True)
    if languages:
        request.setRecognitionLanguages_(languages)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, None)
    ok, error = handler.performRequests_error_([request], None)
    if not ok:
        raise RuntimeError(str(error))
    observations = request.results() or []
    found = []
    for obs in observations:
        candidates = obs.topCandidates_(1)
        if candidates:
            box = obs.boundingBox()             # normalised, origin at the bottom left
            found.append((-(box.origin.y + box.size.height), box.origin.x, str(candidates[0].string())))
    found.sort()
    return [text for _top, _left, text in found]
