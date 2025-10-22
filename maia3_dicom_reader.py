"""
MAIA 3 DICOM Reader
Extracts perimetry data from MAIA 3 DICOM files including private tags
"""

import gzip
import json
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
import pydicom
import numpy as np
from PIL import Image
import io


@dataclass
class MAIA3Patient:
    """Patient information from DICOM"""
    name: str
    patient_id: str
    birth_date: Optional[str]
    sex: Optional[str]
    age: Optional[int]


@dataclass
class MAIA3TestPoint:
    """Visual field test point"""
    x_deg: float  # Cartesian X in degrees
    y_deg: float  # Cartesian Y in degrees
    sensitivity: float  # Sensitivity value in dB (-1 for not seen, 0 for seen at max)
    stimulus_result: str  # "NOT SEEN", "SEEN AT MAX", "SEEN"


@dataclass
class MAIA3PerimetryData:
    """Complete perimetry examination data"""
    patient: MAIA3Patient
    study_date: str
    study_time: str
    laterality: str  # "L" or "R"
    
    # Field of view
    field_horizontal_extent: float  # degrees
    field_vertical_extent: float  # degrees
    
    # Test parameters
    background_luminance: float
    max_stimulus_luminance: float
    stimulus_area: float
    stimulus_presentation_time: float
    
    # Test points
    test_points: List[MAIA3TestPoint]
    
    # Foveal sensitivity
    foveal_sensitivity_measured: bool
    foveal_sensitivity: Optional[float]
    
    # Fixation data
    blind_spot_localized: bool
    blind_spot_x: Optional[float]
    blind_spot_y: Optional[float]
    
    # Reliability
    fixation_losses: Optional[float]
    false_positives: Optional[float]
    false_negatives: Optional[float]
    
    # Test duration
    test_duration: float  # seconds
    
    # Private tag data (JSON)
    item_data: Optional[Dict[str, Any]]
    prl_data: Optional[Dict[str, Any]]
    fixation_data: Optional[Dict[str, Any]]
    
    # Images
    registered_ir_image: Optional[np.ndarray]
    registered_color_image: Optional[np.ndarray]
    
    # Pupil size
    pupil_size_mm: Optional[float]


class MAIA3DICOMReader:
    """Reader for MAIA 3 DICOM perimetry files"""
    
    def __init__(self, dicom_path: str):
        self.dicom_path = dicom_path
        self.ds = pydicom.dcmread(dicom_path)
        
    def read_perimetry_data(self) -> MAIA3PerimetryData:
        """Extract all perimetry data from DICOM file"""
        
        # Read patient information
        patient = self._read_patient_info()
        
        # Read study information
        study_date = self.ds.get("StudyDate", "")
        study_time = self.ds.get("StudyTime", "")
        
        # Read laterality
        laterality = self.ds.get((0x0024, 0x0113), "").value if (0x0024, 0x0113) in self.ds else "R"
        
        # Read field of view
        field_h = float(self.ds.get((0x0024, 0x0010), 0).value) if (0x0024, 0x0010) in self.ds else 36.5
        field_v = float(self.ds.get((0x0024, 0x0011), 0).value) if (0x0024, 0x0011) in self.ds else 36.5
        
        # Read test parameters
        bg_lum = float(self.ds.get((0x0024, 0x0020), 0).value) if (0x0024, 0x0020) in self.ds else 4.0
        max_lum = float(self.ds.get((0x0024, 0x0018), 0).value) if (0x0024, 0x0018) in self.ds else 1000.0
        stim_area = float(self.ds.get((0x0024, 0x0025), 0).value) if (0x0024, 0x0025) in self.ds else 0.43
        stim_time = float(self.ds.get((0x0024, 0x0028), 0).value) if (0x0024, 0x0028) in self.ds else 200.0
        
        # Read test points
        test_points = self._read_test_points()
        
        # Read foveal sensitivity
        fov_measured = self.ds.get((0x0024, 0x0086), "NO").value == "YES" if (0x0024, 0x0086) in self.ds else False
        fov_sens = float(self.ds.get((0x0024, 0x0087), 0).value) if (0x0024, 0x0087) in self.ds and fov_measured else None
        
        # Read blind spot
        bs_localized = self.ds.get((0x0024, 0x0106), "NO").value == "YES" if (0x0024, 0x0106) in self.ds else False
        bs_x = float(self.ds.get((0x0024, 0x0107), 0).value) if (0x0024, 0x0107) in self.ds and bs_localized else None
        bs_y = float(self.ds.get((0x0024, 0x0108), 0).value) if (0x0024, 0x0108) in self.ds and bs_localized else None
        
        # Read reliability metrics
        fix_losses = self._read_fixation_losses()
        false_pos = self._read_false_positives()
        false_neg = self._read_false_negatives()
        
        # Read test duration
        duration = float(self.ds.get((0x0024, 0x0088), 0).value) if (0x0024, 0x0088) in self.ds else 0.0
        
        # Read private tags
        item_data = self._read_private_tag(0x9001, 0x1001)
        prl_data = self._read_private_tag(0x9001, 0x1002)
        fixation_data = self._read_private_tag(0x9001, 0x1003)
        
        # Read images from private tags
        ir_image = self._read_private_image(0x9001, 0x1004)
        color_image = self._read_private_image(0x9001, 0x1005)
        
        # Read pupil size
        pupil_size = self._read_pupil_size()
        
        return MAIA3PerimetryData(
            patient=patient,
            study_date=study_date,
            study_time=study_time,
            laterality=laterality,
            field_horizontal_extent=field_h,
            field_vertical_extent=field_v,
            background_luminance=bg_lum,
            max_stimulus_luminance=max_lum,
            stimulus_area=stim_area,
            stimulus_presentation_time=stim_time,
            test_points=test_points,
            foveal_sensitivity_measured=fov_measured,
            foveal_sensitivity=fov_sens,
            blind_spot_localized=bs_localized,
            blind_spot_x=bs_x,
            blind_spot_y=bs_y,
            fixation_losses=fix_losses,
            false_positives=false_pos,
            false_negatives=false_neg,
            test_duration=duration,
            item_data=item_data,
            prl_data=prl_data,
            fixation_data=fixation_data,
            registered_ir_image=ir_image,
            registered_color_image=color_image,
            pupil_size_mm=pupil_size
        )
    
    def _read_patient_info(self) -> MAIA3Patient:
        """Extract patient information"""
        name = str(self.ds.get("PatientName", ""))
        patient_id = str(self.ds.get("PatientID", ""))
        birth_date = str(self.ds.get("PatientBirthDate", "")) if "PatientBirthDate" in self.ds else None
        sex = str(self.ds.get("PatientSex", "")) if "PatientSex" in self.ds else None
        
        # Try to get age from private data
        age = None
        item_data = self._read_private_tag(0x9001, 0x1001)
        if item_data and "item" in item_data:
            age = item_data["item"].get("age")
        
        return MAIA3Patient(
            name=name,
            patient_id=patient_id,
            birth_date=birth_date,
            sex=sex,
            age=age
        )
    
    def _read_test_points(self) -> List[MAIA3TestPoint]:
        """Extract visual field test points"""
        test_points = []
        
        # Find Visual Field Test Point Sequence (0024,0089)
        if (0x0024, 0x0089) not in self.ds:
            return test_points
        
        point_seq = self.ds[(0x0024, 0x0089)].value
        if not point_seq:
            return test_points
        
        for point in point_seq:
            x_deg = float(point.get((0x0024, 0x0090), 0).value) if (0x0024, 0x0090) in point else 0.0
            y_deg = float(point.get((0x0024, 0x0091), 0).value) if (0x0024, 0x0091) in point else 0.0
            stimulus_result = str(point.get((0x0024, 0x0093), "").value) if (0x0024, 0x0093) in point else "SEEN"
            sensitivity = float(point.get((0x0024, 0x0094), 0).value) if (0x0024, 0x0094) in point else 0.0
            
            test_points.append(MAIA3TestPoint(
                x_deg=x_deg,
                y_deg=y_deg,
                sensitivity=sensitivity,
                stimulus_result=stimulus_result
            ))
        
        return test_points
    
    def _read_fixation_losses(self) -> Optional[float]:
        """Extract fixation loss percentage"""
        if (0x0024, 0x0032) not in self.ds:
            return None
        
        fix_seq = self.ds[(0x0024, 0x0032)].value
        if not fix_seq or len(fix_seq) == 0:
            return None
        
        fix_item = fix_seq[0]
        checked = int(fix_item.get((0x0024, 0x0035), 0).value) if (0x0024, 0x0035) in fix_item else 0
        not_fixated = int(fix_item.get((0x0024, 0x0036), 0).value) if (0x0024, 0x0036) in fix_item else 0
        
        if checked > 0:
            return (not_fixated / checked) * 100.0
        return None
    
    def _read_false_positives(self) -> Optional[float]:
        """Extract false positive percentage"""
        if (0x0024, 0x0034) not in self.ds:
            return None
        
        catch_seq = self.ds[(0x0024, 0x0034)].value
        if not catch_seq or len(catch_seq) == 0:
            return None
        
        catch_item = catch_seq[0]
        fp_estimate = float(catch_item.get((0x0024, 0x0054), 0).value) if (0x0024, 0x0054) in catch_item else None
        
        return fp_estimate
    
    def _read_false_negatives(self) -> Optional[float]:
        """Extract false negative percentage"""
        if (0x0024, 0x0034) not in self.ds:
            return None
        
        catch_seq = self.ds[(0x0024, 0x0034)].value
        if not catch_seq or len(catch_seq) == 0:
            return None
        
        catch_item = catch_seq[0]
        fn_estimate = float(catch_item.get((0x0024, 0x0046), 0).value) if (0x0024, 0x0046) in catch_item else None
        
        return fn_estimate
    
    def _read_private_tag(self, group: int, element: int) -> Optional[Dict[str, Any]]:
        """Read and decompress private tag data (gzipped JSON)"""
        tag = (group, element)
        if tag not in self.ds:
            return None
        
        try:
            data = self.ds[tag].value
            if isinstance(data, bytes):
                # Decompress gzipped data
                decompressed = gzip.decompress(data)
                # Parse JSON
                return json.loads(decompressed.decode('utf-8'))
        except Exception as e:
            print(f"Warning: Could not read private tag {tag}: {e}")
            return None
        
        return None
    
    def _read_private_image(self, group: int, element: int) -> Optional[np.ndarray]:
        """Read JPEG image from private tag"""
        tag = (group, element)
        if tag not in self.ds:
            return None
        
        try:
            data = self.ds[tag].value
            if isinstance(data, bytes):
                # Decode JPEG
                image = Image.open(io.BytesIO(data))
                return np.array(image)
        except Exception as e:
            print(f"Warning: Could not read image from tag {tag}: {e}")
            return None
        
        return None
    
    def _read_pupil_size(self) -> Optional[float]:
        """Extract pupil size from ophthalmic patient clinical information"""
        # Check left eye sequence
        if (0x0024, 0x0114) in self.ds:
            left_seq = self.ds[(0x0024, 0x0114)].value
            if left_seq and len(left_seq) > 0:
                pupil = left_seq[0].get((0x0046, 0x0044))
                if pupil:
                    return float(pupil.value)
        
        # Check right eye sequence
        if (0x0024, 0x0115) in self.ds:
            right_seq = self.ds[(0x0024, 0x0115)].value
            if right_seq and len(right_seq) > 0:
                pupil = right_seq[0].get((0x0046, 0x0044))
                if pupil:
                    return float(pupil.value)
        
        return None


class MAIA3ImageReader:
    """Reader for MAIA 3 DICOM image files (Ophthalmic Photography 8 Bit Image)"""
    
    def __init__(self, dicom_path: str):
        self.dicom_path = dicom_path
        self.ds = pydicom.dcmread(dicom_path)
    
    def read_image(self) -> Optional[np.ndarray]:
        """Extract pixel data from DICOM image"""
        if "PixelData" not in self.ds:
            return None
        
        try:
            # Get pixel array
            pixel_array = self.ds.pixel_array
            
            # Handle multi-frame images
            if len(pixel_array.shape) == 3 and pixel_array.shape[0] > 1:
                # Take first frame
                pixel_array = pixel_array[0]
            
            return pixel_array
        except Exception as e:
            print(f"Warning: Could not read pixel data: {e}")
            return None
    
    def get_image_type(self) -> str:
        """Get image type (TRUECOLOR, INFRARED, CHANNELFILTERED)"""
        if "ImageType" in self.ds:
            image_type = self.ds.ImageType
            if isinstance(image_type, (list, tuple)) and len(image_type) > 3:
                return image_type[3]
        return "UNKNOWN"
    
    def get_laterality(self) -> str:
        """Get image laterality (L or R)"""
        return str(self.ds.get((0x0020, 0x0062), "R").value) if (0x0020, 0x0062) in self.ds else "R"
