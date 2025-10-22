# Advanced Display Features for MAIA Viewer

## Overview

The MAIA Projection Viewer now includes advanced toggle-able display features for analyzing MAIA 2 and MAIA 3 images, including:

1. **PRL Display** - Preferred Retinal Loci markers
2. **Fixation Target Display** - Red circle marking fixation target
3. **Filtered Fixation Points** - Muted blue dots for filtered fixation data
4. **All Fixation Points** - Muted blue dots for all fixation data
5. **True Color Image Support** - Fixed 24-bit color fundus photo display

## Features

### 1. PRL Display (Preferred Retinal Loci)

**Toggle**: "Show PRLs" checkbox

**Markers**:
- **I-PRL** (Item PRL): Purple circle with white edge
- **F-PRL** (Fixation PRL): Turquoise circle with white edge
- **ONH** (Optic Nerve Head): Purple square with white edge

**Appearance**:
- Marker size: 12 points
- Edge width: 2 points
- Alpha: 0.7 (semi-transparent)
- Labels: Displayed in legend

**Data Source**: DICOM private tag `(0x9001, 0x1002)` - PRL data JSON

**Structure**:
```json
{
  "item": {"x_deg": float, "y_deg": float},
  "fixation": {"x_deg": float, "y_deg": float},
  "onh": {"x_deg": float, "y_deg": float}
}
```

### 2. Fixation Target Display

**Toggle**: "Show Fixation Target" checkbox

**Marker**:
- Red circle with white edge
- Marker size: 8 points
- Edge width: 1 point
- Alpha: 0.8

**Purpose**: Shows the intended fixation target location during the exam

**Data Source**: DICOM private tag `(0x9001, 0x1003)` - Fixation data JSON

**Structure**:
```json
{
  "target": {"x_deg": float, "y_deg": float}
}
```

### 3. Filtered Fixation Points

**Toggle**: "Show Filtered Fixation" checkbox

**Marker**:
- Tiny dots (marker size: 3 points)
- Color: Cornflower blue (#6495ED)
- Alpha: 0.5 (muted)
- No edge

**Purpose**: Shows filtered fixation points (quality-controlled fixation data)

**Data Source**: DICOM private tag `(0x9001, 0x1003)` - Fixation data JSON

**Structure**:
```json
{
  "filtered_points": [
    {"x_deg": float, "y_deg": float},
    ...
  ]
}
```

### 4. All Fixation Points

**Toggle**: "Show All Fixation" checkbox

**Marker**:
- Tiny dots (marker size: 3 points)
- Color: Cornflower blue (#6495ED)
- Alpha: 0.4 (more muted than filtered)
- No edge

**Purpose**: Shows all fixation points recorded during the exam (raw data)

**Data Source**: DICOM private tag `(0x9001, 0x1003)` - Fixation data JSON

**Structure**:
```json
{
  "all_points": [
    {"x_deg": float, "y_deg": float},
    ...
  ]
}
```

### 5. True Color Image Display

**Fixed Issue**: Fundus photos now display in full 24-bit color

**Previous Behavior**: All images loaded as grayscale
**New Behavior**: Automatically detects color images and displays them in RGB

**Implementation**:
- `is_color_image()` - Checks if image has 3+ channels
- `load_image_color()` - Loads image in BGR format
- Automatic BGR→RGB conversion for matplotlib display

**Supported Formats**: PNG, JPG, JPEG, BMP (any format with 3+ color channels)

## GUI Layout

### Options Section

**Row 1** - Test Points and Overlays:
- Show Dots
- Show Values
- Show Stim Layer
- Show Blind Spot
- MAIA 2 BBox
- Ignore PRL
- Show DICOM Info

**Row 1b** - DICOM-Specific Features (NEW):
- **Show PRLs**
- **Show Fixation Target**
- **Show Filtered Fixation**
- **Show All Fixation**

**Row 2** - Stim Layer Alpha:
- Slider for transparency adjustment

**Row 3** - Actions:
- Save PNG button

## Usage Examples

### Example 1: Analyzing Fixation Stability

```
1. Load MAIA 3 DICOM file
2. Check "Show Fixation Target" - see intended fixation point
3. Check "Show All Fixation" - see all recorded fixation points
4. Check "Show Filtered Fixation" - see quality-controlled points
5. Compare density and spread of fixation points
```

**Interpretation**:
- Tight cluster around target = stable fixation
- Wide spread = poor fixation stability
- Filtered vs all points = data quality assessment

### Example 2: Identifying Preferred Retinal Loci

```
1. Load MAIA 3 DICOM file
2. Check "Show PRLs"
3. Observe:
   - Purple circle (I-PRL) = Item recognition locus
   - Turquoise circle (F-PRL) = Fixation locus
   - Purple square (ONH) = Optic nerve head
```

**Clinical Significance**:
- I-PRL vs F-PRL separation indicates eccentric viewing
- Distance from ONH helps assess macular pathology
- PRL stability over time tracks disease progression

### Example 3: Viewing True Color Fundus

```
1. Load MAIA 3 DICOM with color fundus photo
2. Check "Use Fundus Image" in DICOM options
3. Image displays in full 24-bit color
4. Overlay test points on color fundus
```

**Benefits**:
- Better anatomical correlation
- Easier identification of pathology
- More intuitive for clinical review

## Technical Details

### Coordinate Conversion

All markers use the same coordinate system:
- **Input**: Degrees of visual angle (x_deg, y_deg)
- **Conversion**: `deg_to_pixels()` function
- **Reference**: Field of view from projection XML
- **Center**: Image center + PRL offset + user offset
- **Flips**: Respects flip_x and flip_y settings

### Color Choices

**Rationale**:
- **Purple (I-PRL, ONH)**: High contrast, distinct from test points
- **Turquoise (F-PRL)**: Different from I-PRL, visible on both light/dark backgrounds
- **Red (Fixation Target)**: Standard fixation marker color
- **Cornflower Blue (Fixation Points)**: Muted to avoid overwhelming display

### Performance Considerations

**Fixation Points**:
- Can be hundreds or thousands of points
- Rendered as individual plot calls (not scatter)
- Small marker size minimizes rendering time
- Alpha blending provides density visualization

**Color Images**:
- Loaded once, cached in memory
- BGR→RGB conversion done once
- No performance impact vs grayscale

## Data Availability

### MAIA 3 DICOM Only

The following features require MAIA 3 DICOM data:
- ✅ Show PRLs
- ✅ Show Fixation Target
- ✅ Show Filtered Fixation
- ✅ Show All Fixation

**Reason**: Data stored in DICOM private tags, not available in MAIA 2 XML format

### MAIA 2 Compatible

The following features work with both MAIA 2 and MAIA 3:
- ✅ Show Dots
- ✅ Show Values
- ✅ Show Stim Layer
- ✅ Show Blind Spot
- ✅ MAIA 2 BBox
- ✅ Ignore PRL
- ✅ True color image display

## Troubleshooting

### PRLs Not Showing

**Possible causes**:
1. Not a MAIA 3 DICOM file
2. PRL data not present in DICOM
3. Checkbox not checked

**Solution**:
- Verify DICOM file has private tag `(0x9001, 0x1002)`
- Check "Show PRLs" checkbox
- Ensure DICOM loaded successfully

### Fixation Points Not Showing

**Possible causes**:
1. Not a MAIA 3 DICOM file
2. Fixation data not present in DICOM
3. Checkbox not checked

**Solution**:
- Verify DICOM file has private tag `(0x9001, 0x1003)`
- Check appropriate checkbox (Target/Filtered/All)
- Ensure DICOM loaded successfully

### Color Image Still Grayscale

**Possible causes**:
1. Image file is actually grayscale
2. Image has only 1 channel
3. Color data corrupted

**Solution**:
- Verify source image is color (check with image viewer)
- Re-export from DICOM if needed
- Check DICOM tag `(0x9001, 0x1005)` for color image

### Too Many Fixation Points (Cluttered)

**Solution**:
- Use "Show Filtered Fixation" instead of "Show All Fixation"
- Filtered points are quality-controlled subset
- Adjust alpha if needed (future feature)

## Code Structure

### New Functions

**`load_image_color(path)`**
- Loads image in BGR color format
- Returns numpy array (H, W, 3)

**`is_color_image(path)`**
- Checks if image has 3+ channels
- Returns boolean

### Modified Functions

**`overlay()`**
- Added parameters: `show_prls`, `show_fixation_target`, `show_filtered_fixation`, `show_all_fixation`, `dicom_data`
- Auto-detects color vs grayscale images
- Renders new markers based on toggle states

**`MaiaGUI.__init__()`**
- Added 4 new BooleanVar variables for toggles

**`MaiaGUI._build_widgets()`**
- Added row1b with 4 new checkboxes

**`MaiaGUI.render()` and `MaiaGUI.save_png()`**
- Pass new parameters to `overlay()` function
- Include `dicom_data` for marker rendering

## Clinical Applications

### 1. Fixation Stability Assessment

**Metrics**:
- Fixation point density
- Distance from target
- Filtered vs all points ratio

**Interpretation**:
- Stable fixation: Tight cluster, high filtered ratio
- Unstable fixation: Wide spread, low filtered ratio
- Eccentric fixation: Offset from target

### 2. PRL Tracking

**Longitudinal Analysis**:
- Track I-PRL and F-PRL positions over time
- Measure PRL stability
- Assess adaptation to scotomas

**Disease Monitoring**:
- PRL migration indicates progression
- Stable PRL suggests adaptation
- Multiple PRLs may indicate confusion

### 3. Anatomical Correlation

**With Color Fundus**:
- Overlay test points on pathology
- Correlate sensitivity with anatomy
- Identify scotoma boundaries

**With PRLs**:
- Relate PRL to anatomical features
- Assess distance from lesions
- Evaluate fixation strategy

## Future Enhancements

Possible improvements:
- **Adjustable marker sizes**: User-configurable marker sizes
- **Color customization**: Choose marker colors
- **Fixation density heatmap**: Visualize fixation concentration
- **PRL history overlay**: Show PRL positions from multiple exams
- **Fixation statistics**: Calculate BCEA, centroid, etc.
- **Export fixation data**: Save fixation points to CSV

## Version History

- **v1.0** (2025-10-22): Initial implementation
  - PRL display (I, F, ONH)
  - Fixation target display
  - Filtered fixation points
  - All fixation points
  - True color image support
  - 4 new toggle checkboxes

## Related Files

- **Implementation**: `maia_projection_viewer.py`
- **DICOM Reader**: `maia3_dicom_reader.py`
- **Documentation**: `ADVANCED_DISPLAY_FEATURES.md` (this file)

## Summary

The advanced display features provide comprehensive tools for analyzing MAIA microperimetry data:

✅ **PRLs** - Visualize preferred retinal loci (I, F, ONH)
✅ **Fixation Target** - See intended fixation point
✅ **Fixation Points** - Analyze fixation stability (filtered and all)
✅ **True Color** - View fundus photos in full color
✅ **Toggle Control** - Easy on/off for each feature
✅ **DICOM Integration** - Seamless access to private tag data

These features enable detailed analysis of fixation behavior, PRL characteristics, and anatomical correlation for both clinical and research applications.
