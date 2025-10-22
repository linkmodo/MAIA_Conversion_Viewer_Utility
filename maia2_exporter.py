"""
MAIA 2 XML Exporter
Converts MAIA 3 DICOM data to MAIA 2 compatible XML format
"""

import math
import xml.etree.ElementTree as ET
from xml.dom import minidom
from typing import List, Optional, Dict, Any
from datetime import datetime
from pathlib import Path
import numpy as np
from PIL import Image

from maia3_dicom_reader import MAIA3PerimetryData, MAIA3TestPoint


def cartesian_to_polar(x_deg: float, y_deg: float) -> tuple[float, float]:
    """
    Convert Cartesian coordinates (degrees) to polar coordinates
    
    Args:
        x_deg: X coordinate in degrees
        y_deg: Y coordinate in degrees
    
    Returns:
        (ray_deg, angle_deg): Ray distance and angle in degrees
    """
    ray_deg = math.sqrt(x_deg**2 + y_deg**2)
    angle_deg = math.degrees(math.atan2(y_deg, x_deg))
    
    # Normalize angle to 0-360 range
    if angle_deg < 0:
        angle_deg += 360.0
    
    return ray_deg, angle_deg


def polar_to_cartesian(ray_deg: float, angle_deg: float) -> tuple[float, float]:
    """
    Convert polar coordinates to Cartesian coordinates (for verification)
    
    Args:
        ray_deg: Ray distance in degrees
        angle_deg: Angle in degrees
    
    Returns:
        (x_deg, y_deg): Cartesian coordinates in degrees
    """
    angle_rad = math.radians(angle_deg)
    x_deg = ray_deg * math.cos(angle_rad)
    y_deg = ray_deg * math.sin(angle_rad)
    return x_deg, y_deg


class MAIA2Exporter:
    """Export MAIA 3 data to MAIA 2 compatible format"""
    
    def __init__(self, maia3_data: MAIA3PerimetryData):
        self.data = maia3_data
        
    def export_projection_xml(self, output_path: str, 
                              machine_id: str = "MAIA3",
                              software_version: str = "3.0.0",
                              hardware_version: str = "3",
                              firmware_version: str = "1.0") -> None:
        """
        Export projection.xml file compatible with MAIA 2 format
        
        Args:
            output_path: Path to save projection.xml
            machine_id: Machine ID to use in export
            software_version: Software version string
            hardware_version: Hardware version string
            firmware_version: Firmware version string
        """
        
        # Create root element
        root = ET.Element("MitProjection")
        
        # Add header
        header = ET.SubElement(root, "Header")
        self._add_header_elements(header, machine_id, software_version, 
                                  hardware_version, firmware_version)
        
        # Add stimuli
        stimuli = ET.SubElement(root, "Stimuli")
        self._add_stimuli_elements(stimuli)
        
        # Pretty print and save
        xml_str = self._prettify_xml(root)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('<?xml version="1.0"?>\n')
            f.write('<!DOCTYPE MitProjectionResults>\n')
            f.write(xml_str)
    
    def _add_header_elements(self, header: ET.Element, machine_id: str,
                            software_version: str, hardware_version: str,
                            firmware_version: str) -> None:
        """Add header elements to projection XML"""
        
        # Software/hardware info
        ET.SubElement(header, "SoftwareVersion").text = software_version
        ET.SubElement(header, "MachineID").text = machine_id
        ET.SubElement(header, "HardwareVersion").text = hardware_version
        ET.SubElement(header, "FirmwareVersion").text = firmware_version
        
        # Patient/Exam IDs (use placeholders or from private data)
        patient_id = "1"
        exam_id = "1"
        if self.data.item_data:
            if "patient" in self.data.item_data:
                patient_id = str(self.data.item_data["patient"].get("int_id", "1"))
            if "item" in self.data.item_data:
                exam_id = str(self.data.item_data["item"].get("int_id", "1"))
        
        ET.SubElement(header, "PatientID").text = patient_id
        ET.SubElement(header, "ExamID").text = exam_id
        ET.SubElement(header, "ExamBaselineID").text = "-1"
        ET.SubElement(header, "ExamType").text = "0"
        ET.SubElement(header, "ExamBaselineType").text = "0"
        ET.SubElement(header, "Completed").text = "1"
        
        # Grid and strategy (from private data if available)
        grid_used = "6"  # Default
        strategy_used = "2"  # Default 4-2
        if self.data.item_data and "item" in self.data.item_data:
            item = self.data.item_data["item"]
            # Map strategy
            strategy_map = {
                "4_2": "2",
                "2_1": "1",
                "zest": "5",
                "zest_fast": "6"
            }
            strategy = item.get("strategy")
            if strategy in strategy_map:
                strategy_used = strategy_map[strategy]
        
        ET.SubElement(header, "GridUsed").text = grid_used
        ET.SubElement(header, "StrategyUsed").text = strategy_used
        
        # Eye
        eye_text = "Left" if self.data.laterality == "L" else "Right"
        ET.SubElement(header, "Eye").text = eye_text
        
        # Date/Time
        date_time = self._format_datetime(self.data.study_date, self.data.study_time)
        ET.SubElement(header, "DateTime").text = date_time
        
        # Age
        age = str(self.data.patient.age) if self.data.patient.age else "0"
        ET.SubElement(header, "Age").text = age
        
        # Stimulus parameters
        ET.SubElement(header, "stimuliDuration_ms").text = f"{self.data.stimulus_presentation_time:.0f}"
        
        # Field of view
        ET.SubElement(header, "fieldDegreesX").text = f"{self.data.field_horizontal_extent:.2f}"
        ET.SubElement(header, "fieldDegreesY").text = f"{self.data.field_vertical_extent:.2f}"
        
        # Fixation center (default to 0,0 unless we have PRL data)
        fixation_x = 0.0
        fixation_y = 0.0
        ET.SubElement(header, "fixationCenterX").text = f"{fixation_x:.2f}"
        ET.SubElement(header, "fixationCenterY").text = f"{fixation_y:.2f}"
        
        # Fixation target parameters
        ET.SubElement(header, "fixTargetIntensity").text = "1023"
        ET.SubElement(header, "smallTargetDiam_deg").text = "1.0"
        ET.SubElement(header, "bigTargetDiam_deg").text = "12.0"
        ET.SubElement(header, "fixationUsed").text = "3"
        
        # Focus position
        focus_diopters = 0.0
        if self.data.item_data and "item" in self.data.item_data:
            focus_diopters = self.data.item_data["item"].get("focus_diopters", 0.0) or 0.0
        focus_mm = focus_diopters * 0.01  # Rough conversion
        ET.SubElement(header, "focusPos_mm").text = f"{focus_mm:.2f}"
        
        # Exam duration
        ET.SubElement(header, "examDuration_s").text = f"{int(self.data.test_duration)}"
        
        # PRL (Preferred Retinal Locus) - extract from private data if available
        prl_x_pix = 0.0
        prl_y_pix = 0.0
        if self.data.item_data and "item" in self.data.item_data:
            item = self.data.item_data["item"]
            if "prl" in item and item["prl"]:
                prl = item["prl"]
                sensor_cfg = item.get("sensor_cfg", {})
                if sensor_cfg:
                    # Convert from percentage to pixels
                    width = sensor_cfg.get("width", 1024)
                    height = sensor_cfg.get("height", 1024)
                    prl_x_pix = prl.get("x_perc", 0.5) * width - width / 2
                    prl_y_pix = prl.get("y_perc", 0.5) * height - height / 2
        
        ET.SubElement(header, "examPRLX_pix").text = f"{prl_x_pix:.2f}"
        ET.SubElement(header, "examPRLY_pix").text = f"{prl_y_pix:.2f}"
        ET.SubElement(header, "baselinePRLX_pix").text = "0.00"
        ET.SubElement(header, "baselinePRLY_pix").text = "0.00"
        ET.SubElement(header, "baselineRotation_deg").text = "0.00"
        ET.SubElement(header, "baselineShiftX_pix").text = "0"
        ET.SubElement(header, "baselineShiftY_pix").text = "0"
        
        # Reliability metrics
        wrong_pressure = 0
        if self.data.item_data and "item" in self.data.item_data:
            results = self.data.item_data["item"].get("results", {})
            if results:
                fp_data = results.get("fp", {})
                if fp_data:
                    wrong_pressure = fp_data.get("events_count", 0)
        
        ET.SubElement(header, "wrongPressureEvents").text = str(wrong_pressure)
        
        # Average reaction time
        avg_reaction = 0
        if self.data.item_data and "item" in self.data.item_data:
            results = self.data.item_data["item"].get("results", {})
            if results:
                avg_reaction = results.get("avg_reaction_time_ms", 0) or 0
        
        ET.SubElement(header, "averageReactionTime_ms").text = str(int(avg_reaction))
        
        # Analysis results
        analysis = ET.SubElement(header, "AnalysisResults")
        self._add_analysis_results(analysis)
    
    def _add_analysis_results(self, analysis: ET.Element) -> None:
        """Add analysis results to header"""
        
        ET.SubElement(analysis, "NN_version").text = "3.0"
        
        # Average sensitivity
        avg_sens = 0.0
        if self.data.test_points:
            valid_sens = [p.sensitivity for p in self.data.test_points if p.sensitivity >= 0]
            if valid_sens:
                avg_sens = sum(valid_sens) / len(valid_sens)
        
        ET.SubElement(analysis, "averageSensitivity").text = f"{avg_sens:.2f}"
        ET.SubElement(analysis, "normalSensitivityThreshold").text = "23.00"
        ET.SubElement(analysis, "abnormalSensitivityThreshold").text = "22.00"
        
        # Fixation center of mass (from private data)
        fix_cm_x = 0.0
        fix_cm_y = 0.0
        if self.data.item_data and "item" in self.data.item_data:
            results = self.data.item_data["item"].get("results", {})
            if results and "analysis_results" in results:
                analysis_res = results["analysis_results"]
                if "fixation_center_of_mass" in analysis_res:
                    cm = analysis_res["fixation_center_of_mass"]
                    sensor_cfg = self.data.item_data["item"].get("sensor_cfg", {})
                    if sensor_cfg:
                        width = sensor_cfg.get("width", 1024)
                        height = sensor_cfg.get("height", 1024)
                        fix_cm_x = cm.get("x_perc", 0.5) * width - width / 2
                        fix_cm_y = cm.get("y_perc", 0.5) * height - height / 2
        
        ET.SubElement(analysis, "fixationCMX_pix").text = f"{fix_cm_x:.2f}"
        ET.SubElement(analysis, "fixationCMY_pix").text = f"{fix_cm_y:.2f}"
        
        # Fixation indices
        fix_index1 = 0.0
        fix_index2 = 0.0
        fix_index_final = 0.0
        if self.data.item_data and "item" in self.data.item_data:
            results = self.data.item_data["item"].get("results", {})
            if results and "analysis_results" in results:
                analysis_res = results["analysis_results"]
                if "fixation_center_of_mass" in analysis_res:
                    cm = analysis_res["fixation_center_of_mass"]
                    stability = cm.get("stability", {})
                    fix_index1 = stability.get("first", 0.0)
                    fix_index2 = stability.get("second", 0.0)
                    fix_index_final = stability.get("final", 0.0)
        
        ET.SubElement(analysis, "fixationIndex1").text = f"{fix_index1:.2f}"
        ET.SubElement(analysis, "fixationIndex2").text = f"{fix_index2:.2f}"
        ET.SubElement(analysis, "fixationIndexFinal").text = f"{fix_index_final:.2f}"
        
        # BCEA (Bivariate Contour Ellipse Area)
        if self.data.item_data and "item" in self.data.item_data:
            results = self.data.item_data["item"].get("results", {})
            if results and "analysis_results" in results:
                analysis_res = results["analysis_results"]
                
                # BCEA 63.2%
                if "bcea_632" in analysis_res and analysis_res["bcea_632"]:
                    bcea = analysis_res["bcea_632"]
                    sensor_cfg = self.data.item_data["item"].get("sensor_cfg", {})
                    pixel_per_deg = sensor_cfg.get("pixel_per_deg", 28.0) if sensor_cfg else 28.0
                    
                    a_pix = bcea.get("a_deg", 0) * pixel_per_deg
                    b_pix = bcea.get("b_deg", 0) * pixel_per_deg
                    area_pix2 = bcea.get("area_deg2", 0) * (pixel_per_deg ** 2)
                    angle_rad = math.radians(bcea.get("angle_deg", 0))
                    
                    bcea_elem = ET.SubElement(analysis, "BCEA")
                    bcea_elem.set("probability", "0.632")
                    bcea_elem.set("a_pix", f"{a_pix:.1f}")
                    bcea_elem.set("b_pix", f"{b_pix:.1f}")
                    bcea_elem.set("area_pix2", f"{area_pix2:.1f}")
                    bcea_elem.set("angle_rad", f"{angle_rad:.3f}")
                
                # BCEA 95.0%
                if "bcea_950" in analysis_res and analysis_res["bcea_950"]:
                    bcea = analysis_res["bcea_950"]
                    sensor_cfg = self.data.item_data["item"].get("sensor_cfg", {})
                    pixel_per_deg = sensor_cfg.get("pixel_per_deg", 28.0) if sensor_cfg else 28.0
                    
                    a_pix = bcea.get("a_deg", 0) * pixel_per_deg
                    b_pix = bcea.get("b_deg", 0) * pixel_per_deg
                    area_pix2 = bcea.get("area_deg2", 0) * (pixel_per_deg ** 2)
                    angle_rad = math.radians(bcea.get("angle_deg", 0))
                    
                    bcea_elem = ET.SubElement(analysis, "BCEA")
                    bcea_elem.set("probability", "0.950")
                    bcea_elem.set("a_pix", f"{a_pix:.1f}")
                    bcea_elem.set("b_pix", f"{b_pix:.1f}")
                    bcea_elem.set("area_pix2", f"{area_pix2:.1f}")
                    bcea_elem.set("angle_rad", f"{angle_rad:.3f}")
        
        ET.SubElement(analysis, "normalAMDThreshold").text = "-1"
        ET.SubElement(analysis, "abnormalAMDThreshold").text = "-1"
    
    def _add_stimuli_elements(self, stimuli: ET.Element) -> None:
        """Add stimulus elements (convert from Cartesian to polar)"""
        
        for idx, point in enumerate(self.data.test_points):
            # Convert Cartesian to polar
            ray_deg, angle_deg = cartesian_to_polar(point.x_deg, point.y_deg)
            
            # Convert sensitivity to negative defect value for MAIA 2 format
            # MAIA 3 stores as positive dB (0-36), MAIA 2 uses negative defect values
            # Convert: defect = -(sensitivity)
            defect_value = -point.sensitivity
            
            # Create stimulus element
            stim = ET.SubElement(stimuli, "Stimulus")
            stim.set("id", str(idx))
            stim.set("final_intensity", str(int(defect_value)))
            stim.set("ray", f"{ray_deg:.6g}")
            stim.set("angle_deg", f"{angle_deg:.6g}")
            
            # Add history (simplified - just final intensity)
            history = ET.SubElement(stim, "history")
            history.text = f"{int(defect_value)},"
        
        # Add blind spot as absolute position if available
        if self.data.blind_spot_localized and self.data.blind_spot_x is not None:
            ray_deg, angle_deg = cartesian_to_polar(self.data.blind_spot_x, self.data.blind_spot_y)
            stim = ET.SubElement(stimuli, "Stimulus")
            stim.set("id", str(len(self.data.test_points)))
            stim.set("final_intensity", "0")
            stim.set("ray", f"{ray_deg:.6g}")
            stim.set("angle_deg", f"{angle_deg:.6g}")
            stim.set("position", "abs")
            history = ET.SubElement(stim, "history")
            history.text = "0," * 7
    
    def export_fixation_targets_xml(self, output_path: str) -> None:
        """
        Export activeFixationTargets.xml file
        
        Args:
            output_path: Path to save activeFixationTargets.xml
        """
        
        root = ET.Element("ExamActiveTargets")
        
        # Extract fixation targets from private data
        fixation_targets = []
        if self.data.item_data and "item" in self.data.item_data:
            item = self.data.item_data["item"]
            fixations = item.get("fixations", [])
            for fix in fixations:
                if "center" in fix and fix["center"]:
                    center = fix["center"]
                    x_deg = center.get("x_deg", 0.0) or 0.0
                    y_deg = center.get("y_deg", 0.0) or 0.0
                    label = fix.get("label", "central")
                    fixation_targets.append((x_deg, y_deg, label))
        
        # If no fixation targets found, add default central target
        if not fixation_targets:
            fixation_targets = [(0.0, 0.0, "central")]
        
        # Add fixation target elements
        for idx, (x_deg, y_deg, label) in enumerate(fixation_targets):
            target = ET.SubElement(root, "FixationTarget")
            target.set("size_deg", "1")
            target.set("x_deg", f"{x_deg:.6g}")
            target.set("y_deg", f"{y_deg:.6g}")
            target.set("id", str(idx))
            target.set("shape", "smallTarget" if "small" in label else "bigTarget")
            target.set("mask", "0x40000")
        
        # Pretty print and save
        xml_str = self._prettify_xml(root)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write('<!DOCTYPE MaiaActiveFixationTargets>\n')
            f.write(xml_str)
    
    def export_ir_image(self, output_path: str, crop_to_1024: bool = False) -> bool:
        """
        Export infrared image as PNG
        
        Args:
            output_path: Path to save stillPicture.png
            crop_to_1024: If True, crop/resize image to 1024x1024 (MAIA 2 resolution)
        
        Returns:
            True if successful, False otherwise
        """
        if self.data.registered_ir_image is None:
            return False
        
        try:
            img = Image.fromarray(self.data.registered_ir_image)
            
            # Crop to MAIA 2 resolution if requested
            if crop_to_1024:
                img = self._crop_to_maia2_resolution(img)
            
            img.save(output_path)
            return True
        except Exception as e:
            print(f"Error saving IR image: {e}")
            return False
    
    def _adjust_prl_for_crop(self):
        """
        Adjust PRL offset and field of view when cropping to 1024x1024 to maintain projection alignment.
        When we crop from center, we need to:
        1. Adjust the PRL offset so projections stay in correct position
        2. Scale the field of view degrees proportionally to the crop
        """
        # Get original image dimensions
        if self.data.registered_ir_image is not None:
            height, width = self.data.registered_ir_image.shape[:2]
        elif self.data.registered_color_image is not None:
            height, width = self.data.registered_color_image.shape[:2]
        else:
            return  # No image to crop
        
        target_size = 1024
        
        # If already 1024x1024, no adjustment needed
        if width == target_size and height == target_size:
            return
        
        # Calculate the crop ratio
        crop_ratio_x = target_size / width
        crop_ratio_y = target_size / height
        
        # Calculate the crop offset (how many pixels we're removing from each side)
        crop_offset_x = (width - target_size) // 2
        crop_offset_y = (height - target_size) // 2
        
        # Adjust field of view degrees proportionally to the crop
        # The cropped image shows a smaller portion of the visual field
        self.data.field_horizontal_extent = self.data.field_horizontal_extent * crop_ratio_x
        self.data.field_vertical_extent = self.data.field_vertical_extent * crop_ratio_y
        
        # Adjust PRL by subtracting the crop offset
        # This shifts the center point to account for the cropped edges
        if self.data.prl_data and "exam" in self.data.prl_data:
            exam_prl = self.data.prl_data["exam"]
            if "x_pix" in exam_prl:
                exam_prl["x_pix"] = exam_prl["x_pix"] - crop_offset_x
            if "y_pix" in exam_prl:
                exam_prl["y_pix"] = exam_prl["y_pix"] - crop_offset_y
    
    def _crop_to_maia2_resolution(self, img: Image.Image) -> Image.Image:
        """
        Crop image to MAIA 2 resolution (1024x1024) from center
        
        Args:
            img: PIL Image to crop
        
        Returns:
            Cropped image
        """
        width, height = img.size
        target_size = 1024
        
        # If already 1024x1024, return as-is
        if width == target_size and height == target_size:
            return img
        
        # Calculate crop box (center crop)
        if width > target_size or height > target_size:
            left = (width - target_size) // 2
            top = (height - target_size) // 2
            right = left + target_size
            bottom = top + target_size
        
        return img.crop((left, top, right, bottom))
    
    def export_color_image(self, output_path: str, crop_to_1024: bool = False) -> bool:
        """
        Export color image as PNG (full RGB color)
        
        Args:
            output_path: Path to save color image
            crop_to_1024: If True, crop image to 1024x1024 (MAIA 2 resolution)
        
        Returns:
            True if successful, False otherwise
        """
        if self.data.registered_color_image is None:
            return False
        
        try:
            # Ensure RGB format (not grayscale)
            color_array = self.data.registered_color_image
            if len(color_array.shape) == 2:
                # If grayscale, convert to RGB
                color_array = np.stack([color_array] * 3, axis=-1)
            
            img = Image.fromarray(color_array.astype(np.uint8))
            
            # Ensure RGB mode
            if img.mode != 'RGB':
                img = img.convert('RGB')
            
            # Crop to MAIA 2 resolution if requested
            if crop_to_1024:
                img = self._crop_to_maia2_resolution(img)
            
            img.save(output_path)
            return True
        except Exception as e:
            print(f"Error saving color image: {e}")
            return False
    
    def export_all(self, output_dir: str, crop_to_1024: bool = False, use_fundus: bool = False) -> Dict[str, bool]:
        """
        Export all MAIA 2 compatible files to a directory
        
        Args:
            output_dir: Directory to save all files
            crop_to_1024: If True, crop images to 1024x1024 from center
            use_fundus: If True, export fundus image as stillPicture.png instead of IR
        
        Returns:
            Dictionary with status of each export
        """
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        results = {}
        
        # If cropping, adjust PRL offset to account for the crop
        if crop_to_1024:
            self._adjust_prl_for_crop()
        
        # Export projection.xml
        try:
            self.export_projection_xml(str(output_path / "projection.xml"))
            results["projection.xml"] = True
        except Exception as e:
            print(f"Error exporting projection.xml: {e}")
            results["projection.xml"] = False
        
        # Export activeFixationTargets.xml
        try:
            self.export_fixation_targets_xml(str(output_path / "activeFixationTargets.xml"))
            results["activeFixationTargets.xml"] = True
        except Exception as e:
            print(f"Error exporting activeFixationTargets.xml: {e}")
            results["activeFixationTargets.xml"] = False
        
        # Export main image (IR or fundus based on use_fundus flag)
        if use_fundus and self.data.registered_color_image is not None:
            # Use fundus image as main image
            results["stillPicture.png"] = self.export_color_image(
                str(output_path / "stillPicture.png"),
                crop_to_1024=crop_to_1024
            )
        else:
            # Use IR image as main image (default)
            results["stillPicture.png"] = self.export_ir_image(
                str(output_path / "stillPicture.png"), 
                crop_to_1024=crop_to_1024
            )
        
        # Export the other image if available
        if use_fundus:
            # If using fundus as main, export IR as alternate
            results["irPicture.png"] = self.export_ir_image(
                str(output_path / "irPicture.png"),
                crop_to_1024=crop_to_1024
            )
        else:
            # If using IR as main, export fundus as alternate (if available)
            if self.data.registered_color_image is not None:
                results["colorPicture.png"] = self.export_color_image(
                    str(output_path / "colorPicture.png"),
                    crop_to_1024=crop_to_1024
                )
        
        return results
    
    @staticmethod
    def _format_datetime(date_str: str, time_str: str) -> str:
        """Format DICOM date/time to MAIA 2 format (YYYY-MM-DD HH:MM)"""
        try:
            # Parse DICOM date (YYYYMMDD)
            if len(date_str) >= 8:
                year = date_str[0:4]
                month = date_str[4:6]
                day = date_str[6:8]
            else:
                return "2024-01-01 00:00"
            
            # Parse DICOM time (HHMMSS.ffffff)
            if len(time_str) >= 4:
                hour = time_str[0:2]
                minute = time_str[2:4]
            else:
                hour = "00"
                minute = "00"
            
            return f"{year}-{month}-{day} {hour}:{minute}"
        except:
            return "2024-01-01 00:00"
    
    @staticmethod
    def _prettify_xml(elem: ET.Element) -> str:
        """Return a pretty-printed XML string"""
        rough_string = ET.tostring(elem, encoding='unicode')
        reparsed = minidom.parseString(rough_string)
        return reparsed.toprettyxml(indent="    ")[23:]  # Skip XML declaration
