"""Linear light to page pixels, shared by the bake and the page builder so both match."""
import numpy as np


def tone(x, exposure=0.92):
    """sRGB with a soft shoulder, so white paper keeps its shading."""
    x = np.clip(np.asarray(x, np.float32) * exposure, 0, None)
    knee = .72
    x = np.where(x > knee, knee + (1 - knee) * (1 - np.exp(-(x - knee) / (1 - knee))), x)
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - .055)


def linear(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= .04045, c / 12.92, np.power((c + .055) / 1.055, 2.4))
