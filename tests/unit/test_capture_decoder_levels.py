"""Controlled neutral patches at the conversion entry points used by OpenCV V4L2."""

import cv2
import numpy as np

LUMA_CODES = [0, 8, 15, 16, 17, 32, 128, 219, 234, 235, 236, 247, 255]


def _neutral_patches():
    return np.tile(np.repeat(np.array(LUMA_CODES, dtype=np.uint8), 8), (8, 1))


def test_yuyv_expands_limited_range_and_clips_headroom():
    luma = _neutral_patches()
    packed = np.stack((luma, np.full_like(luma, 128)), axis=-1)
    decoded = cv2.cvtColor(packed, cv2.COLOR_YUV2BGR_YUYV)
    expected = [0, 0, 0, 0, 1, 19, 130, 236, 254, 255, 255, 255, 255]
    np.testing.assert_array_equal(decoded[4, 4::8], np.repeat(np.array(expected)[:, None], 3, axis=1))


def test_mjpg_retains_full_range_neutral_patches():
    luma = _neutral_patches()
    bgr = cv2.cvtColor(luma, cv2.COLOR_GRAY2BGR)
    ok, jpeg = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 100])
    assert ok
    decoded = cv2.imdecode(jpeg, cv2.IMREAD_COLOR)
    np.testing.assert_allclose(decoded[4, 4::8], bgr[4, 4::8], atol=1)
