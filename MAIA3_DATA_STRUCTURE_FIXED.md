# MAIA 3 DICOM Data Structure - FIXED

## Issue Resolved

The new display features (PRLs, fixation target, fixation points) were not showing because the code expected a different data structure than what's actually in MAIA 3 DICOM files.

## Actual MAIA 3 DICOM Structure

### Private Tags

MAIA 3 stores data in three private tags:

1. **`(0x9001, 0x1001)` - Item Data** (DICOM_Json_Export.json)
   - Main exam data including PRL, fixation targets, results
   
2. **`(0x9001, 0x1002)` - PRL Data** (DICOM_PRLs.json)
   - Actually contains fixation tracking points (misnamed)
   
3. **`(0x9001, 0x1003)` - Fixation Data** (DICOM_Fixation.json)
   - Contains fixation tracking points

### Item Data Structure (Tag 0x9001,0x1001)

```json
{
  "item": {
    "prl": {
      "x_deg": -0.37,
      "y_deg": 0.12,
      "x_perc": 0.49121,
      "y_perc": 0.519306
    },
    "fixations": [
      {
        "label": "point",
        "center": {
          "x_deg": 0,
          "y_deg": 0,
          "x_perc": 0.5,
          "y_perc": 0.5
        }
      }
    ],
    "results": {
      "bs": {
        "coordinates": {
          "x_deg": 15.4,
          "y_deg": 2.56,
          "x_perc": 0.747917,
          "y_perc": 0.476563
        }
      },
      "analysis_results": {
        "fixation_center_of_mass": {
          "x_perc": 0.49353,
          "y_perc": 0.519028,
          "stability": {...}
        }
      }
    }
  }
}
```

### Fixation Data Structure (Tag 0x9001,0x1003)

```json
{
  "points": [
    {
      "quality": 0,
      "x_perc": 0.49376,
      "y_perc": 0.53044,
      "theta_deg": 0,
      "tracking_ok": true,
      "distance_deg": 0.686632,
      "projection_active": false,
      "root_x": 948.025,
      "root_y": 1018.458,
      "timestamp_ms": 264669,
      "tracking_outlier": false
    },
    ...
  ]
}
```

## Feature Mapping

### Show PRLs

**Displays 3 markers:**

1. **Exam PRL** (Purple circle)
   - Source: `item_data['prl']`
   - Position: `x_deg`, `y_deg`
   - This is the PRL used for the exam

2. **Fixation Center of Mass** (Turquoise circle)
   - Source: `item_data['results']['analysis_results']['fixation_center_of_mass']`
   - Position: `x_perc`, `y_perc` (converted to degrees)
   - This is the calculated center of actual fixation

3. **ONH/Blind Spot** (Yellow square)
   - Source: `item_data['results']['bs']['coordinates']`
   - Position: `x_deg`, `y_deg`
   - This is the optic nerve head location

### Show Fixation Target

**Displays 1 marker:**

- **Fixation Target** (Red circle)
  - Source: `item_data['fixations'][0]['center']`
  - Position: `x_deg`, `y_deg`
  - This is the intended fixation point

### Show Filtered Fixation

**Displays many tiny dots:**

- **Filtered Points** (Muted blue dots)
  - Source: `fixation_data['points']`
  - Filter: `tracking_ok=True` AND `tracking_outlier=False`
  - Position: `x_perc`, `y_perc` (converted to degrees)
  - These are quality-controlled fixation points

### Show All Fixation

**Displays many tiny dots:**

- **All Points** (Muted blue dots, more transparent)
  - Source: `fixation_data['points']`
  - No filter applied
  - Position: `x_perc`, `y_perc` (converted to degrees)
  - These are all recorded fixation points

## Coordinate Systems

### Degrees (x_deg, y_deg)
- Center: (0, 0)
- Range: Typically ±20° for MAIA
- Used for: PRL, fixation target, blind spot

### Percentage (x_perc, y_perc)
- Center: (0.5, 0.5)
- Range: 0.0 to 1.0
- Used for: Fixation points, fixation COM

### Conversion Formula

```python
# Percentage to degrees
x_deg = (x_perc - 0.5) * field_of_view_deg_x
y_deg = (y_perc - 0.5) * field_of_view_deg_y

# Degrees to pixels (via deg_to_pixels function)
x_pix, y_pix = deg_to_pixels(x_deg, y_deg, ...)
```

## Code Changes Made

### 1. Updated PRL Display Logic

**Before:**
```python
if 'item' in prl_data:  # Expected nested structure
    item_prl = prl_data['item']
```

**After:**
```python
if dicom_data.item_data and 'prl' in dicom_data.item_data:
    prl = dicom_data.item_data['prl']  # Flat structure
```

### 2. Updated Fixation Target Logic

**Before:**
```python
if 'target' in fix_data:
    target = fix_data['target']
```

**After:**
```python
if 'fixations' in dicom_data.item_data:
    fixation = dicom_data.item_data['fixations'][0]
    center = fixation['center']
```

### 3. Updated Fixation Points Logic

**Before:**
```python
if 'filtered_points' in fix_data:
    for pt in fix_data['filtered_points']:
        if 'x_deg' in pt and 'y_deg' in pt:
```

**After:**
```python
if 'points' in fix_data:
    for pt in fix_data['points']:
        if pt.get('tracking_ok', False) and not pt.get('tracking_outlier', True):
            if 'x_perc' in pt and 'y_perc' in pt:
                x_deg = (pt['x_perc'] - 0.5) * header.field_deg_x
                y_deg = (pt['y_perc'] - 0.5) * header.field_deg_y
```

### 4. Added ONH Display

**New feature:**
```python
if 'bs' in results and 'coordinates' in results['bs']:
    bs_coords = results['bs']['coordinates']
    # Display as yellow square
```

### 5. Added Fixation COM Display

**New feature:**
```python
if 'fixation_center_of_mass' in results['analysis_results']:
    fix_com = results['analysis_results']['fixation_center_of_mass']
    # Display as turquoise circle
```

## Debug Output

When loading a DICOM, you'll now see:

```
======================================================================
DICOM Data Loaded:
======================================================================
✓ DICOM data object: MAIA3PerimetryData
  - Patient: Surname^Name
  - Item data available: True
    Item data keys: ['tracking_available', 'age', 'item_type', ...]
    ✓ Exam PRL: x=-0.37°, y=0.12°
    ✓ Fixation targets: 1 target(s)
      Target: x=0°, y=0°
    ✓ Blind spot (ONH) data available
    ✓ Fixation COM: x=0.49353, y=0.519028
  - Fixation tracking data available: True
    ✓ Total fixation points: 3845
    ✓ Filtered points (tracking_ok & !outlier): 3621
======================================================================
```

## Testing

Run the viewer and load a MAIA 3 DICOM:

1. **Check console output** - Should show data availability
2. **Enable "Show PRLs"** - Should see purple, turquoise, and yellow markers
3. **Enable "Show Fixation Target"** - Should see red circle at (0, 0)
4. **Enable "Show Filtered Fixation"** - Should see blue dot cloud
5. **Enable "Show All Fixation"** - Should see denser blue dot cloud

## Summary

The fix involved:

✅ **Corrected data structure** - Using actual MAIA 3 format
✅ **Updated coordinate conversion** - Percentage to degrees
✅ **Added missing features** - ONH and Fixation COM
✅ **Improved filtering** - Using tracking_ok and tracking_outlier flags
✅ **Enhanced debug output** - Shows actual data structure

All features should now work correctly with MAIA 3 DICOM files!
