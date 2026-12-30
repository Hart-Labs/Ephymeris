"""Each channel's noise, from a few seconds of RHX's highpass waveform stream.

A robust SD (`site_quality.robust_sd`), as spike sorters measure it: the spikes in the signal barely move it. RHX's
own RMS counts them, so on RHX 3.5.2's demo mode it reads 5 to 19 uV where the noise is 5.
"""

from __future__ import annotations

from .site_quality import ADC_LEVELS, robust_sd
from .streams import FrameLayout, WaveformParser


def noise_by_channel(layout: FrameLayout, data: bytes, settle_samples: int) -> dict[str, float]:
    """Native channel name -> noise in microvolts, leaving out the first
    `settle_samples` and any channel that never varied."""
    import numpy as np

    blocks = WaveformParser(layout).feed(data)
    out = {}
    for name, band in layout.amplifier:
        samples = np.concatenate([np.asarray(b.amplifier[name, band], np.int64) for b in blocks])
        noise = robust_sd(np, np.bincount(samples[settle_samples:], minlength=ADC_LEVELS))
        if noise > 0:
            out[name] = round(noise, 2)
    return out
