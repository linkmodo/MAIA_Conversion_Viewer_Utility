"""
MAIA 3 to MAIA 2 Converter - Command Line Interface
Converts MAIA 3 DICOM files to MAIA 2 compatible XML and image format
"""

import argparse
import sys
from pathlib import Path

from maia3_dicom_reader import MAIA3DICOMReader
from maia2_exporter import MAIA2Exporter


def main():
    parser = argparse.ArgumentParser(
        description="Convert MAIA 3 DICOM files to MAIA 2 compatible XML format"
    )
    
    parser.add_argument(
        "dicom_file",
        help="Path to MAIA 3 DICOM perimetry file"
    )
    
    parser.add_argument(
        "-o", "--output",
        default="MAIA2_Export",
        help="Output directory for MAIA 2 files (default: MAIA2_Export)"
    )
    
    parser.add_argument(
        "--machine-id",
        default="MAIA3",
        help="Machine ID for export (default: MAIA3)"
    )
    
    parser.add_argument(
        "--sw-version",
        default="3.0.0",
        help="Software version (default: 3.0.0)"
    )
    
    parser.add_argument(
        "--hw-version",
        default="3",
        help="Hardware version (default: 3)"
    )
    
    parser.add_argument(
        "--fw-version",
        default="1.0",
        help="Firmware version (default: 1.0)"
    )
    
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Preview DICOM information without converting"
    )
    
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose output"
    )
    
    args = parser.parse_args()
    
    # Check if DICOM file exists
    dicom_path = Path(args.dicom_file)
    if not dicom_path.exists():
        print(f"Error: DICOM file not found: {dicom_path}", file=sys.stderr)
        return 1
    
    try:
        # Read DICOM file
        if args.verbose:
            print(f"Reading DICOM file: {dicom_path}")
        
        reader = MAIA3DICOMReader(str(dicom_path))
        data = reader.read_perimetry_data()
        
        # Preview mode
        if args.preview:
            print_preview(data)
            return 0
        
        # Convert to MAIA 2 format
        if args.verbose:
            print(f"Converting to MAIA 2 format...")
        
        exporter = MAIA2Exporter(data)
        
        # Export all files
        output_dir = Path(args.output)
        results = exporter.export_all(str(output_dir))
        
        # Re-export projection.xml with custom settings
        exporter.export_projection_xml(
            str(output_dir / "projection.xml"),
            machine_id=args.machine_id,
            software_version=args.sw_version,
            hardware_version=args.hw_version,
            firmware_version=args.fw_version
        )
        
        # Print results
        print("\nConversion Results:")
        print("=" * 60)
        for filename, success in results.items():
            status = "✓" if success else "✗"
            print(f"  {status} {filename}")
        print("=" * 60)
        print(f"\nOutput directory: {output_dir.absolute()}")
        
        # Check if all succeeded
        if all(results.values()):
            print("\n✓ Conversion completed successfully!")
            return 0
        else:
            print("\n⚠ Some files failed to export", file=sys.stderr)
            return 1
        
    except Exception as e:
        print(f"\nError: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


def print_preview(data):
    """Print DICOM file preview information"""
    print("\n" + "=" * 60)
    print("MAIA 3 DICOM FILE INFORMATION")
    print("=" * 60)
    print()
    
    print("PATIENT INFORMATION:")
    print(f"  Name: {data.patient.name}")
    print(f"  ID: {data.patient.patient_id}")
    print(f"  Birth Date: {data.patient.birth_date or 'N/A'}")
    print(f"  Sex: {data.patient.sex or 'N/A'}")
    print(f"  Age: {data.patient.age or 'N/A'}")
    print()
    
    print("EXAM INFORMATION:")
    print(f"  Study Date: {data.study_date}")
    print(f"  Study Time: {data.study_time}")
    print(f"  Laterality: {'Left' if data.laterality == 'L' else 'Right'} Eye")
    print(f"  Test Duration: {data.test_duration:.1f} seconds")
    print()
    
    print("FIELD OF VIEW:")
    print(f"  Horizontal: {data.field_horizontal_extent:.2f}°")
    print(f"  Vertical: {data.field_vertical_extent:.2f}°")
    print()
    
    print("TEST PARAMETERS:")
    print(f"  Background Luminance: {data.background_luminance:.2f} cd/m²")
    print(f"  Max Stimulus Luminance: {data.max_stimulus_luminance:.2f} cd/m²")
    print(f"  Stimulus Area: {data.stimulus_area:.2f} deg²")
    print(f"  Stimulus Duration: {data.stimulus_presentation_time:.0f} ms")
    print()
    
    print("TEST POINTS:")
    print(f"  Total Points: {len(data.test_points)}")
    if data.test_points:
        seen_count = sum(1 for p in data.test_points if p.sensitivity >= 0)
        not_seen_count = sum(1 for p in data.test_points if p.sensitivity == -1)
        print(f"  Seen: {seen_count}")
        print(f"  Not Seen: {not_seen_count}")
        
        # Sample points
        print(f"\n  Sample Points (first 5):")
        for i, point in enumerate(data.test_points[:5]):
            print(f"    Point {i+1}: ({point.x_deg:.2f}°, {point.y_deg:.2f}°) "
                  f"→ Sensitivity: {point.sensitivity:.1f} dB ({point.stimulus_result})")
        
        # Calculate average sensitivity
        valid_sens = [p.sensitivity for p in data.test_points if p.sensitivity >= 0]
        if valid_sens:
            avg_sens = sum(valid_sens) / len(valid_sens)
            print(f"\n  Average Sensitivity: {avg_sens:.2f} dB")
    print()
    
    print("FOVEAL SENSITIVITY:")
    if data.foveal_sensitivity_measured:
        print(f"  Measured: Yes")
        print(f"  Value: {data.foveal_sensitivity:.2f} dB")
    else:
        print(f"  Measured: No")
    print()
    
    print("RELIABILITY:")
    if data.fixation_losses is not None:
        print(f"  Fixation Losses: {data.fixation_losses:.1f}%")
    if data.false_positives is not None:
        print(f"  False Positives: {data.false_positives:.1f}%")
    if data.false_negatives is not None:
        print(f"  False Negatives: {data.false_negatives:.1f}%")
    print()
    
    print("IMAGES:")
    print(f"  IR Image: {'Available' if data.registered_ir_image is not None else 'Not Available'}")
    if data.registered_ir_image is not None:
        print(f"    Size: {data.registered_ir_image.shape}")
    print(f"  Color Image: {'Available' if data.registered_color_image is not None else 'Not Available'}")
    if data.registered_color_image is not None:
        print(f"    Size: {data.registered_color_image.shape}")
    print()
    
    if data.pupil_size_mm is not None:
        print(f"PUPIL SIZE: {data.pupil_size_mm:.2f} mm")
        print()
    
    print("PRIVATE DATA:")
    print(f"  Item Data: {'Available' if data.item_data else 'Not Available'}")
    print(f"  PRL Data: {'Available' if data.prl_data else 'Not Available'}")
    print(f"  Fixation Data: {'Available' if data.fixation_data else 'Not Available'}")
    print()
    
    print("=" * 60)


if __name__ == "__main__":
    sys.exit(main())
