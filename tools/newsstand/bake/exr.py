"""Read Blender's EXR output back as float arrays, and turn light into page pixels."""
import bpy
import numpy as np


def read(path):
    im = bpy.data.images.load(path, check_existing=False)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    bpy.data.images.remove(im)
    return a.reshape(h, w, 4)[::-1].copy()


def tone(x, exposure=0.92):
    """Linear light to sRGB with a soft shoulder, so white paper keeps its texture."""
    x = np.clip(np.asarray(x, np.float32) * exposure, 0, None)
    knee = .72
    x = np.where(x > knee, knee + (1 - knee) * (1 - np.exp(-(x - knee) / (1 - knee))), x)
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - .055)
