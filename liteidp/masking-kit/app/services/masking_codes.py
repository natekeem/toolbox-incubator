"""Detect code geometry with the OpenCV backend installed with PaddleOCR."""
import math


def locate_codes(image):
    import cv2
    import numpy as np

    grey = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
    qr = cv2.QRCodeDetector()
    barcode = cv2.barcode_BarcodeDetector()
    results = []
    for category, detector in (("qr_code", qr), ("barcode", barcode)):
        if category == "qr_code":
            found, points = detector.detectMulti(grey)
            if not found:
                found, points = detector.detect(grey)
        else:
            found, points = detector.detect(grey)
            if not found:
                for scale in (.7, .48):
                    scaled = cv2.resize(grey, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                    found, points = detector.detect(scaled)
                    if found and points is not None:
                        points *= (image.width/scaled.shape[1], image.height/scaled.shape[0])
                        break
        if not found or points is None:
            continue
        for polygon in np.asarray(points).reshape(-1, 4, 2)[:100]:
            if not np.isfinite(polygon).all():
                continue
            x, y = polygon.min(axis=0)
            right, bottom = polygon.max(axis=0)
            extension = max(5, round(min(right-x, bottom-y)*.1))
            box = (max(0, math.floor(x)-extension), max(0, math.floor(y)-extension),
                   min(image.width, math.ceil(right)+extension), min(image.height, math.ceil(bottom)+extension))
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            results.append((category, box))
    return results
