"""SDR stage names and VSR modes, also used before native runtime bootstrap."""

PIPELINE_ORDER = ("crop", "eye_contact", "background", "vsr", "image_tune")
EARLY_PIPELINE_ORDER = ("crop", "vsr", "eye_contact", "background", "image_tune")
SAMPLE_STAGES = (*PIPELINE_ORDER, "denoise", "bicubic")
GPU_STAGES = {"eye_contact", "background", "vsr", "denoise"}

VSR_SAME_SIZE_QUALITIES = range(8, 16)
VSR_QUALITIES = (0, 1, 2, 3, 4, *range(8, 20), 21, 23)
