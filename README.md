# MAIA Microperimetry Tools

Unified Python application for working with MAIA microperimetry data from both MAIA 2 and MAIA 3 devices.

## Features

- **🔄 MAIA 3 to MAIA 2 Converter** - Convert MAIA 3 DICOM files to MAIA 2 XML format
- **👁️ Integrated Projection Viewer** - Visualize test points on fundus images for both formats
- **✏️ PHI Editing** - Modify patient information during conversion
- **⚙️ Device Information Editing** - Customize device metadata
- **📦 Standalone Executable** - No Python installation required
- **🎯 Unified GUI** - Single application for conversion and viewing

---

## Quick Start

### Option 1: Unified GUI Application (Recommended)

**Run from Python:**
```bash
python maia3_converter_gui.py
```

**Or use the standalone executable:**
```bash
MAIA_Converter.exe
```

**Features:**
- **Converter Tab**: Convert MAIA 3 DICOM to MAIA 2 format
  - Edit patient information (PHI)
  - Modify device information
  - Preview DICOM metadata
  - Batch conversion support
- **Viewer Tab**: Visualize MAIA data
  - Direct DICOM loading and viewing
  - MAIA 2 folder viewing
  - Automatic format detection
  - Interactive parameter adjustment

### Option 2: Standalone Projection Viewer

**GUI Mode:**
```bash
python maia_projection_viewer.py --gui
```

**Features:**
- Browse and load MAIA 3 DICOM files directly
- Browse and load MAIA 2 folders
- Automatic DICOM conversion (temporary)
- Real-time visualization

### Option 3: Command Line Converter

```bash
python maia3_converter_cli.py your_maia3_file.dcm -o output_folder
```

---

## What It Does

### MAIA 3 to MAIA 2 Conversion
- Reads MAIA 3 DICOM files (standard and private tags)
- Converts Cartesian coordinates to Polar coordinates
- Exports MAIA 2 compatible files:
  - `projection.xml` - Exam data with test points
  - `activeFixationTargets.xml` - Fixation targets
  - `stillPicture.png` - IR fundus image
  - `colorPicture.png` - Color image (if available)

### PHI and Device Information Editing
- **Patient Information**: First name, last name, patient ID, date of birth, gender
- **Device Information**: Manufacturer, model, machine ID, serial number, software/hardware/firmware versions
- All fields are optional and can be modified during conversion

### Projection Viewing
- Visualizes test points overlaid on fundus images
- Supports both MAIA 2 and MAIA 3 formats
- Interactive parameter adjustment
- Export to PNG

---

## Supported Formats

### MAIA 2 Format
- **Files**: XML + PNG
  - `stillPicture.png` – IR fundus image
  - `projection.xml` – Exam data with test points (polar coordinates)
  - `activeFixationTargets.xml` – Optional fixation targets
  - `stim_layer.png` – Optional colored overlay

### MAIA 3 Format
- **Files**: DICOM (`.dcm`)
  - Automatically converted to MAIA 2 format
  - Extracts images and perimetry data from DICOM
  - Supports direct viewing without manual conversion

## Installation

### Option 1: Use Standalone Executable (No Installation Required)

Download `MAIA_Converter.exe` from the `dist` folder - no Python or dependencies needed!

### Option 2: Run from Python Source

**Create virtual environment:**
```bash
python -m venv .venv
```

**Activate virtual environment:**
```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# Windows Command Prompt
.venv\Scripts\activate.bat

# Linux/Mac
source .venv/bin/activate
```

**Install dependencies:**
```bash
pip install -r requirements.txt
```

**Required packages:**
- `pydicom>=2.4.0` - DICOM file reading
- `pillow>=10.0.0` - Image processing
- `numpy>=1.24.0` - Array operations
- `matplotlib>=3.7.0` - Visualization
- `opencv-python>=4.8.0` - Image operations
- `tkinter` - GUI (included with Python)

## Usage Guide

### Unified GUI Application

**Launch the application:**
```bash
python maia3_converter_gui.py
# OR
MAIA_Converter.exe
```

#### Converter Tab

1. **Select DICOM file**: Click "Browse..." to select MAIA 3 DICOM file
2. **Choose output directory**: Click "Browse..." to select output folder (optional - defaults to DICOM location)
3. **Edit PHI (optional)**: Modify patient information fields
4. **Edit device info (optional)**: Modify device metadata
5. **Preview**: Review DICOM information in the preview pane
6. **Convert**: Click "Convert to MAIA 2" to generate MAIA 2 files
7. **View results**: Click "Open in Viewer" to visualize the converted data

#### Viewer Tab

**For MAIA 3 DICOM:**
- Click "Browse DICOM" and select `.dcm` file
- Automatically converts and loads for viewing
- Click "Render" to visualize

**For MAIA 2 data:**
- Click "Browse Folder" and select folder containing MAIA 2 files
- Auto-detects: `stillPicture.png`, `projection.xml`, `activeFixationTargets.xml`, `stim_layer.png`
- Click "Render" to visualize

**Adjust parameters:**
- Offset X/Y: Fine-tune center position
- Flip X/Y: Mirror axes if needed
- Ignore PRL: Disable PRL offset from XML
- Alpha Stim: Adjust stim layer transparency
- Show Values: Toggle sensitivity values on test points

**Export:**
- Click "Save PNG" to export visualization

### Standalone Projection Viewer

**GUI Mode:**
```bash
python maia_projection_viewer.py --gui
```

**CLI Mode - Folder:**
```bash
python maia_projection_viewer.py --folder "MAIA raw data"
```

**CLI Mode - Individual Files:**
```bash
python maia_projection_viewer.py ^
  --ir "MAIA raw data/stillPicture.png" ^
  --projection "MAIA raw data/projection.xml" ^
  --fixation "MAIA raw data/activeFixationTargets.xml" ^
  --stim-layer "MAIA raw data/stim_layer.png" ^
  --save overlay.png
```

**CLI Options:**
- `--offset-x`, `--offset-y` - Fine-tune center position
- `--flip-x` - Mirror left/right
- `--no-flip-y` - Disable Y-axis inversion
- `--ignore-prl` - Ignore PRL offset from XML
- `--alpha-stim 0.5` - Adjust stim layer transparency
- `--no-show-values` - Hide sensitivity values on test points

### Command Line Converter

**Basic conversion:**
```bash
python maia3_converter_cli.py exam.dcm
```

**Specify output directory:**
```bash
python maia3_converter_cli.py exam.dcm -o output_folder
```

**Batch conversion:**
```bash
for %f in (*.dcm) do python maia3_converter_cli.py "%f"
```

## Technical Details

### Coordinate Conversion

**Cartesian to Polar:**
- MAIA 3 uses Cartesian coordinates (x, y) in degrees
- MAIA 2 uses polar coordinates (ray, angle) in degrees
- Conversion: `ray = sqrt(x² + y²)`, `angle = atan2(y, x)`

**Projection Mapping:**
- `projection.xml/Header/fieldDegreesX` and `fieldDegreesY` define the field of view
- Degrees to pixels: `sx = width/fieldDegreesX`, `sy = height/fieldDegreesY`
- Each stimulus has polar coordinates `(ray, angle_deg)` converted to Cartesian: `x_deg = ray*cos(θ)`, `y_deg = ray*sin(θ)`
- Pixel center = image center + PRL offsets + user offsets
- Fixation targets from `activeFixationTargets.xml` are plotted relative to fixation center

### File Structure

**MAIA 2 Export:**
```
output_folder/
├── projection.xml              # Exam data with test points
├── activeFixationTargets.xml   # Fixation targets
├── stillPicture.png            # IR fundus image
└── colorPicture.png            # Color image (if available)
```

**DICOM Tags Used:**
- Standard DICOM tags: Patient info, exam date, device info
- Private DICOM tags: Perimetry data, test points, images
- See `MAIA DICOM Object Description rev.01.txt` for full specification

## Building Executable

**Build from source:**
```bash
build_exe.bat
```

**Or manually with PyInstaller:**
```bash
pyinstaller --onefile --windowed --name "MAIA_Converter" ^
  --add-data "maia_projection_viewer.py;." ^
  --add-data "maia3_dicom_reader.py;." ^
  --add-data "maia2_exporter.py;." ^
  maia3_converter_gui.py
```

**Output:** `dist/MAIA_Converter.exe` (~75 MB)

## Project Structure

**Core modules:**
- `maia3_converter_gui.py` - Unified GUI application (converter + viewer)
- `maia_projection_viewer.py` - Standalone projection viewer
- `maia3_dicom_reader.py` - DICOM file reader
- `maia2_exporter.py` - MAIA 2 XML/image exporter
- `maia3_converter_cli.py` - Command-line converter

**Utilities:**
- `test_converter.py` - Coordinate conversion tests
- `cleanup.py` - File cleanup utility
- `build_exe.bat` - Executable builder

**Documentation:**
- `README.md` - This file
- `INTEGRATED_VIEWER_SUMMARY.md` - Viewer integration details
- `MAIA2_BBOX_CROP_FEATURE.md` - Bounding box crop feature
- `DEPENDENCY_ANALYSIS.md` - Dependency information
- `FILE_CLEANUP_GUIDE.md` - Cleanup guide

## Troubleshooting

**DICOM not loading:**
- Verify file is valid MAIA 3 DICOM
- Check that `pydicom` is installed
- Review console for error messages

**Image alignment issues:**
- Adjust `--offset-x` and `--offset-y` parameters
- Try `--flip-x` or `--flip-y` if mirrored
- Use `--ignore-prl` to disable PRL offset

**Missing dependencies:**
```bash
pip install -r requirements.txt
```

**Executable won't run:**
- Check Windows Defender/antivirus
- Run from command prompt to see error messages
- Verify file is not corrupted

## Notes

- PHI editing is optional - leave fields empty to use DICOM values
- Device information editing is optional - leave fields empty to use DICOM values
- Temporary DICOM conversions are automatically cleaned up
- All coordinate conversions are validated with test suite
- Supports both MAIA 2 and MAIA 3 formats in unified interface
