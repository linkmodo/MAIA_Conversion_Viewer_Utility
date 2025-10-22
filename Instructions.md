# Plotting MAIA Microperimetry (MP) Points on an En Face DICOM Image

This guide explains, step by step, how to convert MAIA microperimetry polar coordinates (ray, angle) into pixel coordinates and overlay them on an en face IR/fundus DICOM image.

It mirrors the math used in `maia_projection_viewer.py` and generalizes it to DICOM inputs. Use it as a checklist and reference when integrating into your own code.

> **Quick Start:** Use the GUI viewer with folder selection: `python maia_projection_viewer.py --gui`
> Browse to a folder containing your MAIA files and the viewer will auto-detect all required files.

---

## 1) Inputs you need
- **DICOM en face image** (2D) loaded via `pydicom`.
- **MAIA projection data** providing, at minimum:
  - `fieldDegreesX`, `fieldDegreesY` (total field-of-view in degrees covered by the image)
  - A list of MP test locations as polar coordinates: `ray` (deg), `angle_deg` (deg)
  - Optional: `examPRLX_pix`, `examPRLY_pix` (center shift in pixels) and `fixationCenterX/Y` (deg)
- Optional overlay assets: fixation target(s) in degrees, an additional colored PNG layer.

> If you don’t have `fieldDegreesX/Y` in the DICOM, read them from the MAIA XML (`projection.xml` Header). Most en face DICOMs won’t carry FoV degrees directly.

---

## 2) Read the DICOM image
```python
import pydicom
import numpy as np

# Load DICOM
ds = pydicom.dcmread(path_to_dicom)
img = ds.pixel_array.astype(np.float32)  # shape: (H, W)

# Optional contrast normalization (simple)
img = (img - img.min()) / max(1e-6, (img.max() - img.min()))
```

Notes:
- Look at `ds.PhotometricInterpretation` (`MONOCHROME1` vs `MONOCHROME2`). If `MONOCHROME1`, you may want to invert for display.
- Typical en face frames don’t use `PixelSpacing (0028,0030)` for angular mapping. You’ll use FoV degrees and image pixels instead.

---

## 3) Define the degrees→pixels mapping
Given image width `W`, height `H`, and total FoV degrees `Fx = fieldDegreesX`, `Fy = fieldDegreesY`:

- Horizontal scale: `sx = W / Fx`
- Vertical scale: `sy = H / Fy`

You also need the pixel center `C = (cx, cy)` from which polar rays are emitted. Common choices:
- Image center: `(W/2, H/2)`
- Image center plus MAIA PRL shift: `(W/2 + examPRLX_pix, H/2 + examPRLY_pix)`

> In MAIA XML, PRL is often the center-of-fixation shift in pixels during the exam. If your DICOM is already fixation-centered, use `--ignore-prl` or drop the PRL shift.

---

## 4) Convert each MP point
MAIA polar coordinates are `(ray_deg, angle_deg)` in degrees of visual angle. Convert polar→Cartesian in degrees, then degrees→pixels:

```python
import math

def polar_to_cartesian_deg(ray_deg, angle_deg):
    th = math.radians(angle_deg)
    x_deg = ray_deg * math.cos(th)
    y_deg = ray_deg * math.sin(th)
    return x_deg, y_deg

# Axis conventions
# - Image x increases to the right
# - Image y increases downward
# - MAIA angles typically: 0°→right (temporal), 90°→up (superior)
#   Therefore we invert Y unless you know your image already matches.

flip_x = False        # set True if left-right is mirrored
invert_y = True       # invert degrees Y when mapping to image pixels

# Mapping function
def deg_to_pixels(x_deg, y_deg, W, H, Fx, Fy, cx, cy, flip_x=False, invert_y=True):
    if flip_x:
        x_deg = -x_deg
    if invert_y:
        y_deg = -y_deg
    sx = W / Fx
    sy = H / Fy
    x_pix = cx + x_deg * sx
    y_pix = cy + y_deg * sy
    return x_pix, y_pix
```

For each MP point:
```python
x_deg, y_deg = polar_to_cartesian_deg(ray, angle_deg)
x_pix, y_pix = deg_to_pixels(x_deg, y_deg, W, H, Fx, Fy, cx, cy, flip_x, invert_y)
```

---

## 5) Fixation targets (optional)
If you have fixation targets with coordinates `(x_deg, y_deg)` relative to fixation center, convert with the same `deg_to_pixels()` and plot a cross/marker.

```python
# Example for one target
ft_x_pix, ft_y_pix = deg_to_pixels(
    ft_x_deg - fixationCenterX_deg,
    ft_y_deg - fixationCenterY_deg,
    W, H, Fx, Fy, cx, cy,
    flip_x, invert_y,
)
```

---

## 6) Overlay on the DICOM image
```python
import matplotlib.pyplot as plt

H, W = img.shape
fig, ax = plt.subplots(figsize=(6, 6))
ax.imshow(img, cmap="gray")

xs, ys = [], []
for ray, angle_deg in mp_points:  # list of (ray_deg, angle_deg)
    xd, yd = polar_to_cartesian_deg(ray, angle_deg)
    x, y = deg_to_pixels(xd, yd, W, H, Fx, Fy, cx, cy, flip_x, invert_y)
    xs.append(x); ys.append(y)

ax.scatter(xs, ys, s=30, c='yellow', edgecolors='k', linewidths=0.3)
ax.set_xlim([0, W]); ax.set_ylim([H, 0])
ax.set_title("MP points over en face DICOM")
plt.tight_layout(); plt.show()
```

---

## 7) Getting/choosing the center `C = (cx, cy)`
- **Best**: Use the tracked fixation center (PRL) from MAIA when your DICOM corresponds to the same acquisition framing.
- **Practical**: Start with image center and fine-tune with small pixel offsets until the stimulus ring aligns with the fovea.
- **GUI reference**: In `maia_projection_viewer.py`, the center is: `cx = W/2 + offset_x + (ignore_prl ? 0 : examPRLX_pix)` and similarly for `cy`.

---

## 8) Angle and axis pitfalls (troubleshooting)
- **Mirrored left/right**: set `flip_x=True`.
- **Points appear upside-down**: toggle `invert_y`.
- **Ring too large/small**: verify `fieldDegreesX/Y` match the actual image FoV. If your DICOM is cropped, adjust scales accordingly.
- **Shifted center**: adjust offsets or ignore PRL.
- **Photometric interpretation**: if `MONOCHROME1`, invert intensities for display only; it does not affect coordinates.

---

## 9) Minimal end-to-end example (DICOM + XML)
```python
import pydicom, xml.etree.ElementTree as ET, math, numpy as np, matplotlib.pyplot as plt

# 1) Load DICOM
ds = pydicom.dcmread(dicomp)
img = ds.pixel_array.astype(np.float32)
H, W = img.shape

# 2) Parse MAIA projection.xml for FoV and points
root = ET.parse(projection_xml).getroot()
Fx = float(root.findtext('Header/fieldDegreesX'))
Fy = float(root.findtext('Header/fieldDegreesY'))
prl_x = float(root.findtext('Header/examPRLX_pix'))
prl_y = float(root.findtext('Header/examPRLY_pix'))

mp_points = []
for s in root.find('Stimuli').findall('Stimulus'):
    ray = float(s.attrib['ray'])
    ang = float(s.attrib['angle_deg'])
    mp_points.append((ray, ang))

# 3) Center and mapping
cx, cy = W/2 + prl_x, H/2 + prl_y
flip_x, invert_y = False, True
sx, sy = W/Fx, H/Fy

xs, ys = [], []
for ray, ang in mp_points:
    th = math.radians(ang)
    x_deg, y_deg = ray*math.cos(th), ray*math.sin(th)
    if flip_x: x_deg = -x_deg
    if invert_y: y_deg = -y_deg
    xs.append(cx + x_deg*sx)
    ys.append(cy + y_deg*sy)

# 4) Plot
fig, ax = plt.subplots(figsize=(6,6))
ax.imshow(img, cmap='gray')
ax.scatter(xs, ys, s=30, c='yellow', edgecolors='k', linewidths=0.3)
ax.set_xlim([0,W]); ax.set_ylim([H,0])
plt.tight_layout(); plt.show()
```

---

## 10) Validation checklist
- **Centering**: Does the ring center align with the fovea/PRL?
- **Orientation**: Does 0° lie temporal and 90° superior? If not, toggle `flip_x` / `invert_y`.
- **Scale**: Does the outer ring diameter in pixels match `Fx`/`Fy` given your configured degrees? If not, your FoV or cropping differs.

---

## 11) Mapping summary (formulas)
- Degrees→pixels scales:
  - `sx = W / fieldDegreesX`
  - `sy = H / fieldDegreesY`
- Polar→Cartesian (deg):
  - `x_deg = ray * cos(angle_deg * π/180)`
  - `y_deg = ray * sin(angle_deg * π/180)`
- Pixel coordinates:
  - `x_pix = cx + sgnx * x_deg * sx`, where `sgnx = -1 if flip_x else 1`
  - `y_pix = cy + sgny * y_deg * sy`, where `sgny = -1 if invert_y else 1`

These are the exact relations used by the app in `maia_projection_viewer.py` (`deg_to_pixels()` and `polar_deg_to_cartesian()`).

---

## 12) When DICOM geometry is available
For some modalities/exports you may see geometric tags:
- `PixelSpacing (0028,0030)`
- `ImageOrientationPatient (0020,0037)`
- `ImagePositionPatient (0020,0032)`

En face fundus images rarely encode angular FoV in standard tags. If you do have a **calibrated angular size** in degrees per mm and a **mm-per-pixel** from `PixelSpacing`, you can derive degrees-per-pixel and avoid `fieldDegreesX/Y`. Otherwise, prefer the MAIA FoV from XML.

---

## 13) Practical defaults
- Start with `cx, cy = W/2, H/2` and `invert_y=True`.
- If left/right mirror: `flip_x=True`.
- Add PRL offsets if your MAIA exam used fixation offsets.
- Use a few known points to validate orientation and scale before plotting all points.

---