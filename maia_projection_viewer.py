import argparse
import math
import os
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List, Tuple, Optional
import tempfile
import shutil

import cv2
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# Import MAIA 3 DICOM reader and exporter
try:
    from maia3_dicom_reader import MAIA3DICOMReader
    from maia2_exporter import MAIA2Exporter, cartesian_to_polar
    DICOM_SUPPORT = True
except ImportError:
    DICOM_SUPPORT = False
    print("Warning: MAIA 3 DICOM support not available. Install pydicom and pillow.")


@dataclass
class MaiaHeader:
    field_deg_x: float
    field_deg_y: float
    exam_prl_x_pix: float
    exam_prl_y_pix: float
    fixation_center_x_deg: float
    fixation_center_y_deg: float


@dataclass
class Stimulus:
    id: int
    ray_deg: float
    angle_deg: float
    final_intensity: float
    position_mode: str  # "rel" or "abs" (if present in file)


@dataclass
class FixationTarget:
    x_deg: float
    y_deg: float
    size_deg: float
    shape: str


def parse_projection_xml(xml_path: str) -> Tuple[MaiaHeader, List[Stimulus]]:
    tree = ET.parse(xml_path)
    root = tree.getroot()

    header_node = root.find("Header")
    if header_node is None:
        raise ValueError("projection.xml missing <Header>")

    def _get_text_float(tag: str) -> float:
        el = header_node.find(tag)
        if el is None or el.text is None:
            raise ValueError(f"Missing header tag: {tag}")
        return float(el.text)

    header = MaiaHeader(
        field_deg_x=_get_text_float("fieldDegreesX"),
        field_deg_y=_get_text_float("fieldDegreesY"),
        exam_prl_x_pix=_get_text_float("examPRLX_pix"),
        exam_prl_y_pix=_get_text_float("examPRLY_pix"),
        fixation_center_x_deg=_get_text_float("fixationCenterX"),
        fixation_center_y_deg=_get_text_float("fixationCenterY"),
    )

    stim_nodes = root.find("Stimuli")
    if stim_nodes is None:
        raise ValueError("projection.xml missing <Stimuli>")

    stimuli: List[Stimulus] = []
    for s in stim_nodes.findall("Stimulus"):
        sid = int(s.attrib.get("id", "-1"))
        ray = float(s.attrib.get("ray", "0"))
        angle_deg = float(s.attrib.get("angle_deg", "0"))
        final_intensity = float(s.attrib.get("final_intensity", "0"))
        position_mode = s.attrib.get("position", "rel")
        stimuli.append(Stimulus(sid, ray, angle_deg, final_intensity, position_mode))

    return header, stimuli


def parse_fixation_targets_xml(xml_path: str) -> List[FixationTarget]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    fix_list: List[FixationTarget] = []
    # Search recursively since MAIA files may wrap targets in ExamActiveTargets
    for node in root.findall(".//FixationTarget"):
        size_deg = float(node.attrib.get("size_deg", "1"))
        x_deg = float(node.attrib.get("x_deg", "0"))
        y_deg = float(node.attrib.get("y_deg", "0"))
        shape = node.attrib.get("shape", "unknown")
        fix_list.append(FixationTarget(x_deg=x_deg, y_deg=y_deg, size_deg=size_deg, shape=shape))
    return fix_list


def deg_to_pixels(
    x_deg: float,
    y_deg: float,
    img_w: int,
    img_h: int,
    field_deg_x: float,
    field_deg_y: float,
    center_xy: Tuple[float, float],
    flip_x: bool = False,
    flip_y: bool = True,
) -> Tuple[float, float]:
    """
    Convert visual degrees to image pixels.

    By convention here: angle 0 deg points to +x (right), 90 deg points to +y (superior).
    Image coordinates: x increases to right, y increases down. So we invert y unless flip_y=False.
    """
    sx = img_w / field_deg_x
    sy = img_h / field_deg_y

    if flip_x:
        x_deg = -x_deg
    if flip_y:
        y_deg = -y_deg

    cx, cy = center_xy
    x_pix = cx + x_deg * sx
    y_pix = cy + y_deg * sy
    return x_pix, y_pix


def polar_deg_to_cartesian(ray_deg: float, angle_deg: float) -> Tuple[float, float]:
    th = math.radians(angle_deg)
    x = ray_deg * math.cos(th)
    y = ray_deg * math.sin(th)
    return x, y


def load_image_gray(path: str) -> np.ndarray:
    img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise FileNotFoundError(f"Cannot read image: {path}")
    return img


def load_image_color(path: str) -> np.ndarray:
    """Load image in color (BGR format)"""
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Cannot read image: {path}")
    return img


def is_color_image(path: str) -> bool:
    """Check if image is color or grayscale"""
    try:
        img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if img is None:
            return False
        return len(img.shape) == 3 and img.shape[2] >= 3
    except:
        return False


def color_for_intensity(val: float) -> str:
    # Map to MAIA colormap: 0 dB (purple/no sensitivity) to -36 dB (green/max sensitivity)
    # Based on standard MAIA sensitivity scale
    if val <= -30:
        return "#00FF00"  # Bright green (excellent sensitivity, -30 to -36)
    elif val <= -26:
        return "#7FFF00"  # Chartreuse green (-26 to -30)
    elif val <= -22:
        return "#BFFF00"  # Yellow-green (-22 to -26)
    elif val <= -18:
        return "#FFFF00"  # Yellow (-18 to -22)
    elif val <= -14:
        return "#FFD700"  # Gold (-14 to -18)
    elif val <= -10:
        return "#FFA500"  # Orange (-10 to -14)
    elif val <= -6:
        return "#FF6347"  # Tomato/light red (-6 to -10)
    elif val <= -3:
        return "#FF0000"  # Red (-3 to -6)
    elif val <= -1:
        return "#DC143C"  # Crimson (-1 to -3)
    else:
        return "#8B008B"  # Dark magenta/purple (0 and above, no sensitivity)


def overlay(
    ir_img_path: str,
    projection_xml: str,
    fixation_xml: Optional[str] = None,
    stim_layer_path: Optional[str] = None,
    offset_x_pix: float = 0.0,
    offset_y_pix: float = 0.0,
    flip_x: bool = False,
    flip_y: bool = True,
    alpha_stim_layer: float = 0.35,
    save_path: Optional[str] = None,
    ignore_prl: bool = False,
    ax: Optional[plt.Axes] = None,
    show_values: bool = True,
    show_maia2_bbox: bool = False,
    show_dots: bool = True,
    show_stim_layer: bool = True,
    show_blind_spot: bool = True,
    show_prls: bool = False,
    show_fixation_target: bool = False,
    show_filtered_fixation: bool = False,
    show_all_fixation: bool = False,
    dicom_data = None,
):
    header, stimuli = parse_projection_xml(projection_xml)
    fix_targets = (
        parse_fixation_targets_xml(fixation_xml) if fixation_xml and os.path.exists(fixation_xml) else []
    )

    # Load image - check if it's color or grayscale
    if is_color_image(ir_img_path):
        ir = load_image_color(ir_img_path)
        ir_rgb = cv2.cvtColor(ir, cv2.COLOR_BGR2RGB)  # Convert BGR to RGB for matplotlib
        h, w = ir.shape[:2]
        is_color = True
    else:
        ir = load_image_gray(ir_img_path)
        ir_rgb = ir
        h, w = ir.shape
        is_color = False

    # Center is image center plus optional offsets and, by default, exam PRL
    prl_x = 0.0 if ignore_prl else header.exam_prl_x_pix
    prl_y = 0.0 if ignore_prl else header.exam_prl_y_pix
    cx = w / 2.0 + offset_x_pix + prl_x
    cy = h / 2.0 + offset_y_pix + prl_y

    # Use provided axes if any; otherwise create our own figure/axes
    ax_provided = ax  # Store whether axis was provided
    if ax is None:
        fig, ax_local = plt.subplots(figsize=(8, 8))
        ax = ax_local
    else:
        fig = ax.figure
    
    # Display image with exact pixel coordinates (no interpolation at edges)
    # aspect='equal' maintains aspect ratio, axes will be adjusted to fit
    if is_color:
        ax.imshow(ir_rgb, extent=[0, w, h, 0], aspect='equal', interpolation='nearest')
    else:
        ax.imshow(ir_rgb, cmap="gray", extent=[0, w, h, 0], aspect='equal', interpolation='nearest')

    # Optional stim layer (only if show_stim_layer is True)
    if show_stim_layer and stim_layer_path and os.path.exists(stim_layer_path):
        stim_layer = cv2.imread(stim_layer_path, cv2.IMREAD_UNCHANGED)
        if stim_layer is not None:
            if stim_layer.ndim == 2:
                ax.imshow(stim_layer, cmap="gray", alpha=alpha_stim_layer, 
                         extent=[0, w, h, 0], aspect='equal', interpolation='nearest')
            else:
                ax.imshow(cv2.cvtColor(stim_layer, cv2.COLOR_BGR2RGB), alpha=alpha_stim_layer,
                         extent=[0, w, h, 0], aspect='equal', interpolation='nearest')

    # Plot fixation targets (deg -> px)
    for ft in fix_targets:
        x_pix, y_pix = deg_to_pixels(
            ft.x_deg - header.fixation_center_x_deg,
            ft.y_deg - header.fixation_center_y_deg,
            w,
            h,
            header.field_deg_x,
            header.field_deg_y,
            (cx, cy),
            flip_x=flip_x,
            flip_y=flip_y,
        )
        ax.plot(x_pix, y_pix, marker="+", color="lime", markersize=max(6, ft.size_deg * 2), linewidth=1.5)
    
    # Plot blind spot (optic nerve) location if available and enabled
    # Blind spot is marked with position="abs" in the XML
    if show_blind_spot:
        blind_spot_plotted = False
        for s in stimuli:
            if s.position_mode == "abs":
                # This is the blind spot location
                x_deg, y_deg = polar_deg_to_cartesian(s.ray_deg, s.angle_deg)
                x_pix, y_pix = deg_to_pixels(
                    x_deg,
                    y_deg,
                    w,
                    h,
                    header.field_deg_x,
                    header.field_deg_y,
                    (cx, cy),
                    flip_x=flip_x,
                    flip_y=flip_y,
                )
                # Draw blind spot marker (yellow circle)
                ax.plot(x_pix, y_pix, marker='o', markersize=10, 
                       markerfacecolor='none', markeredgecolor='yellow', 
                       markeredgewidth=1.5)
                blind_spot_plotted = True
                break  # Only one blind spot

    # Plot stimuli (excluding blind spot)
    xs: List[float] = []
    ys: List[float] = []
    cs: List[str] = []
    for s in stimuli:
        # Skip blind spot (it's already plotted separately)
        if s.position_mode == "abs":
            continue
            
        # Convert polar degrees to cartesian degrees around fixation
        x_deg, y_deg = polar_deg_to_cartesian(s.ray_deg, s.angle_deg)
        x_pix, y_pix = deg_to_pixels(
            x_deg,
            y_deg,
            w,
            h,
            header.field_deg_x,
            header.field_deg_y,
            (cx, cy),
            flip_x=flip_x,
            flip_y=flip_y,
        )
        xs.append(x_pix)
        ys.append(y_pix)
        cs.append(color_for_intensity(s.final_intensity))
        
        # Add sensitivity value label
        if show_values:
            # Use absolute value to always display positive
            abs_value = abs(s.final_intensity)
            # Format value: show integer if whole number, otherwise 1 decimal
            if abs_value == int(abs_value):
                label_text = f"{int(abs_value)}"
            else:
                label_text = f"{abs_value:.1f}"
            
            # Offset text to the right and slightly up so it doesn't cover the dot
            ax.text(x_pix + 8, y_pix - 3, label_text,
                   fontsize=8, fontweight='bold',
                   ha='left', va='center',
                   color='white',
                   bbox=dict(boxstyle='round,pad=0.3', facecolor='black', alpha=0.7, edgecolor='none'))

    # Only show dots if show_dots is True
    if show_dots:
        ax.scatter(xs, ys, c=cs, s=30, edgecolors="k", linewidths=0.3)
    
    # Draw MAIA 2 resolution bounding box (1024x1024) if requested
    if show_maia2_bbox:
        # Calculate center of the bounding box
        bbox_size = 1024
        bbox_cx = w / 2.0
        bbox_cy = h / 2.0
        bbox_x1 = bbox_cx - bbox_size / 2
        bbox_y1 = bbox_cy - bbox_size / 2
        bbox_x2 = bbox_cx + bbox_size / 2
        bbox_y2 = bbox_cy + bbox_size / 2
        
        # Draw rectangle
        from matplotlib.patches import Rectangle
        rect = Rectangle((bbox_x1, bbox_y1), bbox_size, bbox_size,
                        linewidth=2, edgecolor='cyan', facecolor='none',
                        linestyle='--')
        ax.add_patch(rect)
    
    # Display PRLs (Preferred Retinal Loci) if requested
    if show_prls and dicom_data:
        # Check for item_data (main exam data) which contains PRL info
        # Data is nested: item_data['item']['prl']
        item = dicom_data.item_data.get('item', {}) if dicom_data.item_data else {}
        if item and 'prl' in item:
            print(f"\n[DEBUG] Rendering Exam PRL from item_data['item']")
            prl = item['prl']
            if 'x_deg' in prl and 'y_deg' in prl:
                x_pix, y_pix = deg_to_pixels(
                    prl['x_deg'],
                    prl['y_deg'],
                    w, h,
                    header.field_deg_x,
                    header.field_deg_y,
                    (cx, cy),
                    flip_x=flip_x,
                    flip_y=flip_y,
                )
                ax.plot(x_pix, y_pix, marker='o', markersize=12,
                       markerfacecolor='purple', markeredgecolor='white',
                       markeredgewidth=2, alpha=0.7, label='Exam PRL')
        
        # Check for blind spot (ONH) in results
        if item and 'results' in item:
            results = item['results']
            if 'bs' in results and 'coordinates' in results['bs']:
                print(f"\n[DEBUG] Rendering ONH (Blind Spot) from results")
                bs_coords = results['bs']['coordinates']
                if 'x_deg' in bs_coords and 'y_deg' in bs_coords:
                    x_pix, y_pix = deg_to_pixels(
                        bs_coords['x_deg'],
                        bs_coords['y_deg'],
                        w, h,
                        header.field_deg_x,
                        header.field_deg_y,
                        (cx, cy),
                        flip_x=flip_x,
                        flip_y=flip_y,
                    )
                    ax.plot(x_pix, y_pix, marker='s', markersize=12,
                           markerfacecolor='yellow', markeredgecolor='white',
                           markeredgewidth=2, alpha=0.7, label='ONH (Blind Spot)')
        
        # Check for fixation center of mass (F-PRL equivalent)
        if item and 'results' in item:
            results = item['results']
            if 'analysis_results' in results and 'fixation_center_of_mass' in results['analysis_results']:
                print(f"\n[DEBUG] Rendering Fixation Center of Mass (F-PRL)")
                fix_com = results['analysis_results']['fixation_center_of_mass']
                if 'x_perc' in fix_com and 'y_perc' in fix_com:
                    # Convert percentage to degrees
                    # Assuming image center is at 0.5, 0.5 in percentage
                    x_deg = (fix_com['x_perc'] - 0.5) * header.field_deg_x
                    y_deg = (fix_com['y_perc'] - 0.5) * header.field_deg_y
                    x_pix, y_pix = deg_to_pixels(
                        x_deg,
                        y_deg,
                        w, h,
                        header.field_deg_x,
                        header.field_deg_y,
                        (cx, cy),
                        flip_x=flip_x,
                        flip_y=flip_y,
                    )
                    ax.plot(x_pix, y_pix, marker='o', markersize=12,
                           markerfacecolor='turquoise', markeredgecolor='white',
                           markeredgewidth=2, alpha=0.7, label='Fixation COM')
    
    # Display fixation target (red circle) if requested
    if show_fixation_target and dicom_data and dicom_data.item_data:
        # Check for fixation target in item_data['item']
        item = dicom_data.item_data.get('item', {}) if dicom_data.item_data else {}
        if item and 'fixations' in item and len(item['fixations']) > 0:
            print(f"\n[DEBUG] Rendering fixation target from item_data['item']")
            fixation = item['fixations'][0]  # First fixation target
            if 'center' in fixation:
                center = fixation['center']
                if 'x_deg' in center and 'y_deg' in center:
                    x_pix, y_pix = deg_to_pixels(
                        center['x_deg'],
                        center['y_deg'],
                        w, h,
                        header.field_deg_x,
                        header.field_deg_y,
                        (cx, cy),
                        flip_x=flip_x,
                        flip_y=flip_y,
                    )
                    ax.plot(x_pix, y_pix, marker='o', markersize=8,
                           markerfacecolor='red', markeredgecolor='white',
                           markeredgewidth=1, alpha=0.8, label='Fixation Target')
    
    # Display filtered fixation points (muted blue dots) if requested
    # Filtered = tracking_ok=True and tracking_outlier=False
    # MAIA 3 uses Cartesian coordinates (x_perc, y_perc) NOT polar
    if show_filtered_fixation and dicom_data and dicom_data.fixation_data:
        print(f"\n[DEBUG] Rendering filtered fixation points (MAIA 3 Cartesian)")
        fix_data = dicom_data.fixation_data
        if 'points' in fix_data:
            points = fix_data['points']
            filtered_count = 0
            for pt in points:
                # Filter: tracking_ok=True and tracking_outlier=False
                if pt.get('tracking_ok', False) and not pt.get('tracking_outlier', True):
                    if 'root_x' in pt and 'root_y' in pt:
                        # MAIA 3: Use root_x, root_y directly (already in pixel coordinates)
                        # These are Cartesian pixel coordinates on the image
                        x_pix = pt['root_x']
                        y_pix = pt['root_y']
                        ax.plot(x_pix, y_pix, marker='.', markersize=2,
                               markerfacecolor='#6495ED', markeredgecolor='none',
                               alpha=0.5)
                        filtered_count += 1
            print(f"[DEBUG] Rendered {filtered_count} filtered fixation points")
    
    # Display all fixation points (muted blue dots) if requested
    # MAIA 3 uses Cartesian coordinates (root_x, root_y in pixels)
    if show_all_fixation and dicom_data and dicom_data.fixation_data:
        print(f"\n[DEBUG] Rendering all fixation points (MAIA 3 Cartesian)")
        fix_data = dicom_data.fixation_data
        if 'points' in fix_data:
            points = fix_data['points']
            all_count = 0
            for pt in points:
                if 'root_x' in pt and 'root_y' in pt:
                    # MAIA 3: Use root_x, root_y directly (already in pixel coordinates)
                    # These are Cartesian pixel coordinates on the image
                    x_pix = pt['root_x']
                    y_pix = pt['root_y']
                    ax.plot(x_pix, y_pix, marker='.', markersize=2,
                           markerfacecolor='#6495ED', markeredgecolor='none',
                           alpha=0.3)
                    all_count += 1
            print(f"[DEBUG] Rendered {all_count} total fixation points")
    
    ax.set_xlim([0, w])
    ax.set_ylim([h, 0])  # invert to standard image orientation
    ax.axis('off')  # Hide axes, labels, and ticks

    # Only apply tight_layout if we created our own figure (not in GUI mode)
    # tight_layout can add unwanted margins
    if ax_provided is None:
        fig.tight_layout()
    
    if save_path:
        fig.savefig(save_path, dpi=200)
        print(f"Saved overlay: {save_path}")
    else:
        # Only show if we created our own figure (i.e., not embedded in GUI)
        if ax is not None and ax.figure is not None and ax.figure.canvas is not None:
            # In GUI case, caller will draw the canvas
            pass
        else:
            plt.show()


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Project MAIA stimuli onto IR enface image")
    p.add_argument("--folder", default=None, help="Path to folder containing MAIA files (auto-detects files)")
    p.add_argument("--ir", default=None, help="Path to IR enface image (e.g., stillPicture.png)")
    p.add_argument("--projection", default=None, help="Path to projection.xml")
    p.add_argument("--fixation", default=None, help="Path to activeFixationTargets.xml")
    p.add_argument("--stim-layer", default=None, help="Optional colored PNG of stimulus layout to overlay")
    p.add_argument("--offset-x", type=float, default=0.0, help="Additional X pixel offset to center")
    p.add_argument("--offset-y", type=float, default=0.0, help="Additional Y pixel offset to center")
    p.add_argument("--flip-x", action="store_true", help="Flip x-axis when mapping degrees to pixels")
    p.add_argument("--no-flip-y", action="store_true", help="Do not invert y-axis (by default Y is inverted for image coords)")
    p.add_argument("--alpha-stim", type=float, default=0.35, help="Alpha for stim layer overlay")
    p.add_argument("--ignore-prl", action="store_true", help="Ignore header examPRL*_pix offsets when centering")
    p.add_argument("--no-show-values", action="store_true", help="Hide sensitivity values on test points")
    p.add_argument("--save", default=None, help="If provided, save overlay image to this path instead of showing")
    p.add_argument("--gui", action="store_true", help="Launch graphical user interface")
    return p


def auto_detect_files(folder: str) -> dict:
    """Auto-detect MAIA files in a folder"""
    files = {
        'ir': None,
        'projection': None,
        'fixation': None,
        'stim_layer': None,
        'dicom': None
    }
    
    if not os.path.isdir(folder):
        return files
    
    # Look for standard filenames
    for filename in os.listdir(folder):
        filepath = os.path.join(folder, filename)
        if not os.path.isfile(filepath):
            continue
        
        filename_lower = filename.lower()
        
        # MAIA 3 DICOM file
        if filename_lower.endswith('.dcm'):
            files['dicom'] = filepath
        # IR image
        elif 'stillpicture' in filename_lower and filename_lower.endswith(('.png', '.jpg', '.jpeg', '.bmp')):
            files['ir'] = filepath
        # Projection XML
        elif 'projection' in filename_lower and filename_lower.endswith('.xml'):
            files['projection'] = filepath
        # Fixation XML
        elif 'fixation' in filename_lower and filename_lower.endswith('.xml'):
            files['fixation'] = filepath
        # Stim layer
        elif 'stim' in filename_lower and 'layer' in filename_lower and filename_lower.endswith(('.png', '.jpg', '.jpeg', '.bmp')):
            files['stim_layer'] = filepath
    
    return files


def convert_dicom_to_temp_folder(dicom_path: str, crop_to_1024: bool = False, use_fundus: bool = False) -> Optional[tuple]:
    """Convert MAIA 3 DICOM to temporary MAIA 2 format for viewing
    
    Args:
        dicom_path: Path to MAIA 3 DICOM file
        crop_to_1024: If True, crop images to 1024x1024 from center
        use_fundus: If True, use fundus image instead of IR image
        
    Returns:
        Tuple of (temp_dir, dicom_data) or None if failed
    """
    if not DICOM_SUPPORT:
        raise RuntimeError("DICOM support not available. Install pydicom and pillow.")
    
    try:
        # Read DICOM
        reader = MAIA3DICOMReader(dicom_path)
        data = reader.read_perimetry_data()
        
        # Create temporary directory
        temp_dir = tempfile.mkdtemp(prefix="maia_dicom_")
        
        # Export to MAIA 2 format with optional cropping and fundus selection
        exporter = MAIA2Exporter(data)
        results = exporter.export_all(temp_dir, crop_to_1024=crop_to_1024, use_fundus=use_fundus)
        
        # Check if required files were created
        if not results.get('projection.xml') or not results.get('stillPicture.png'):
            shutil.rmtree(temp_dir, ignore_errors=True)
            return None
        
        return (temp_dir, data)  # Return both temp dir and DICOM data
    except Exception as e:
        print(f"Error converting DICOM: {e}")
        return None


def main():
    # If no arguments provided, or --gui set, launch GUI
    if len(sys.argv) == 1:
        run_gui()
        return

    parser = build_arg_parser()
    # Allow parsing when --gui is present without requiring required args
    if "--gui" in sys.argv:
        run_gui()
        return

    args = parser.parse_args()
    
    # Auto-detect files from folder if provided
    if args.folder:
        detected = auto_detect_files(args.folder)
        # Use detected files if individual files not specified
        if not args.ir:
            args.ir = detected['ir']
        if not args.projection:
            args.projection = detected['projection']
        if not args.fixation:
            args.fixation = detected['fixation']
        if not args.stim_layer:
            args.stim_layer = detected['stim_layer']
    
    # Check required files
    if not args.ir or not os.path.exists(args.ir):
        print("Error: IR image not found", file=sys.stderr)
        sys.exit(1)
    if not args.projection or not os.path.exists(args.projection):
        print("Error: projection.xml not found", file=sys.stderr)
        sys.exit(1)
    
    # Warn about missing optional files
    if args.fixation and not os.path.exists(args.fixation):
        print(f"Warning: Fixation file not found: {args.fixation}")
        args.fixation = None
    if args.stim_layer and not os.path.exists(args.stim_layer):
        print(f"Warning: Stim layer file not found: {args.stim_layer}")
        args.stim_layer = None

    overlay(
        ir_img_path=args.ir,
        projection_xml=args.projection,
        fixation_xml=args.fixation,
        stim_layer_path=args.stim_layer,
        offset_x_pix=args.offset_x,
        offset_y_pix=args.offset_y,
        flip_x=args.flip_x,
        flip_y=(not args.no_flip_y),
        alpha_stim_layer=args.alpha_stim,
        ignore_prl=args.ignore_prl,
        save_path=args.save,
        show_values=(not args.no_show_values),
    )


class MaiaGUI:
    def __init__(self, root, standalone=True):
        self.root = root
        self.standalone = standalone
        
        if standalone:
            self.root.title("MAIA Projection Viewer (MAIA 2 & 3)")
            self.root.geometry("1000x850")
        
        # Setup DPI-aware font scaling
        self._setup_dpi_scaling()

        # Default paths (empty by default)
        self.var_folder = tk.StringVar(value="")
        self.var_dicom = tk.StringVar(value="")
        self.var_ir = tk.StringVar(value="")
        self.var_proj = tk.StringVar(value="")
        self.var_fix = tk.StringVar(value="")
        self.var_layer = tk.StringVar(value="")

        self.var_offset_x = tk.DoubleVar(value=0.0)
        self.var_offset_y = tk.DoubleVar(value=0.0)
        self.var_flip_x = tk.BooleanVar(value=False)
        self.var_flip_y_inv = tk.BooleanVar(value=True)  # invert Y by default
        self.var_ignore_prl = tk.BooleanVar(value=False)
        self.var_alpha = tk.DoubleVar(value=0.35)
        self.var_show_values = tk.BooleanVar(value=True)  # show sensitivity values by default
        self.var_show_maia2_bbox = tk.BooleanVar(value=False)  # show MAIA 2 bounding box
        self.var_show_dots = tk.BooleanVar(value=True)  # show projection dots
        self.var_show_stim_layer = tk.BooleanVar(value=True)  # show stim layer
        self.var_show_blind_spot = tk.BooleanVar(value=True)  # show blind spot marker
        self.var_crop_dicom = tk.BooleanVar(value=False)  # crop MAIA 3 DICOM to 1024x1024
        self.var_use_fundus = tk.BooleanVar(value=False)  # use fundus image instead of IR
        self.var_show_prls = tk.BooleanVar(value=False)  # show PRLs (I, F, ONH)
        self.var_show_fixation_target = tk.BooleanVar(value=False)  # show fixation target
        self.var_show_filtered_fixation = tk.BooleanVar(value=False)  # show filtered fixation points
        self.var_show_all_fixation = tk.BooleanVar(value=False)  # show all fixation points
        self.var_show_dicom_info = tk.BooleanVar(value=True)  # show DICOM info overlay
        
        # Zoom state
        self.zoom_level = 1.0  # 1.0 = fit to window (default)
        self.zoom_center_x = 0.5  # Center of zoom (0-1, relative to image)
        self.zoom_center_y = 0.5
        
        self.temp_dicom_dir = None  # Track temporary DICOM conversion folder
        self.auto_render_enabled = False  # Enable after first successful render
        self.dicom_data = None  # Store DICOM data for info display
        self.var_show_dicom_info = tk.BooleanVar(value=True)  # Show DICOM info by default
        self.info_text_obj = None  # Matplotlib text object for info display
        self.popout_window = None  # Track pop-out window
        self.canvas_frame = None  # Store canvas frame reference

        self._build_widgets()
        
        # Setup auto-render callbacks after widgets are built
        self._setup_auto_render_callbacks()
    
    def _setup_dpi_scaling(self):
        """Setup DPI-aware font scaling"""
        try:
            # Get DPI scaling factor
            dpi = self.root.winfo_fpixels('1i')
            scale_factor = dpi / 96.0  # 96 DPI is standard
            
            # Base font sizes
            base_size = 14
            label_frame_size = 14
            
            # Scale fonts
            scaled_size = int(base_size * scale_factor)
            scaled_label_frame = int(label_frame_size * scale_factor)
            
            # Apply scaled fonts to ALL tkinter elements
            default_font = ('Segoe UI', scaled_size)
            label_frame_font = ('Segoe UI', scaled_label_frame, 'bold')
            
            # Apply to all widget types
            self.root.option_add('*Font', default_font)
            self.root.option_add('*TLabel*Font', default_font)
            self.root.option_add('*TButton*Font', default_font)
            self.root.option_add('*TCheckbutton*Font', default_font)
            self.root.option_add('*TEntry*Font', default_font)
            self.root.option_add('*TCombobox*Font', default_font)
            self.root.option_add('*TLabelframe*Font', label_frame_font)
            self.root.option_add('*TLabelframe.Label*Font', label_frame_font)
            
            # Store for later use
            self.scaled_font = default_font
            self.scaled_label_frame_font = label_frame_font
        except:
            # Fallback to default fonts
            self.scaled_font = ('Segoe UI', 14)
            self.scaled_label_frame_font = ('Segoe UI', 14, 'bold')
    
    def __del__(self):
        """Cleanup temporary DICOM folder on exit"""
        self._cleanup_temp_dicom()

    def _row_file_display(self, parent, label, var):
        """Display detected file path (read-only)"""
        frm = ttk.Frame(parent)
        ttk.Label(frm, text=label, width=14).pack(side=tk.LEFT)
        entry = ttk.Entry(frm, textvariable=var, width=70, state='readonly')
        entry.pack(side=tk.LEFT, padx=4, fill=tk.X, expand=True)
        return frm
    
    def _browse_folder(self):
        """Browse for folder containing MAIA files"""
        folder = filedialog.askdirectory(
            title="Select folder containing MAIA files",
            initialdir=self.var_folder.get() or "."
        )
        if folder:
            self.var_folder.set(folder)
            self._auto_detect_files()
    
    def _browse_dicom(self):
        """Browse for MAIA 3 DICOM file"""
        if not DICOM_SUPPORT:
            messagebox.showerror("DICOM Support Not Available",
                               "MAIA 3 DICOM support requires pydicom and pillow.\n"
                               "Install with: pip install pydicom pillow")
            return
        
        dicom_file = filedialog.askopenfilename(
            title="Select MAIA 3 DICOM file",
            filetypes=[("DICOM files", "*.dcm"), ("All files", "*.*")],
            initialdir=os.path.dirname(self.var_dicom.get() or ".")
        )
        if dicom_file:
            self._load_dicom(dicom_file)
    
    def _on_dicom_option_change(self):
        """Handle DICOM option changes (crop or fundus toggle)"""
        # If DICOM is loaded, reload with new options
        dicom_path = self.var_dicom.get()
        if dicom_path and os.path.exists(dicom_path):
            self._load_dicom(dicom_path)
    
    def _load_dicom(self, dicom_path: str):
        """Load and convert MAIA 3 DICOM file"""
        self.var_dicom.set(dicom_path)
        self._update_status("Converting MAIA 3 DICOM...")
        
        # Cleanup previous temp folder
        self._cleanup_temp_dicom()
        
        # Convert DICOM to temp folder with crop option
        crop_to_1024 = bool(self.var_crop_dicom.get())
        use_fundus = bool(self.var_use_fundus.get())
        result = convert_dicom_to_temp_folder(dicom_path, crop_to_1024=crop_to_1024, use_fundus=use_fundus)
        
        if not result:
            self._update_status("Error: Failed to convert DICOM file", error=True)
            messagebox.showerror("DICOM Conversion Failed",
                               "Could not convert MAIA 3 DICOM file.\n"
                               "Check that it's a valid MAIA perimetry DICOM.")
            return
        
        temp_dir, dicom_data = result
        self.temp_dicom_dir = temp_dir
        self.dicom_data = dicom_data  # Store DICOM data for info display
        
        # Debug: Print DICOM data availability
        print("\n" + "="*70)
        print("DICOM Data Loaded:")
        print("="*70)
        if dicom_data:
            print(f"✓ DICOM data object: {type(dicom_data).__name__}")
            print(f"  - Patient: {dicom_data.patient.name if dicom_data.patient else 'N/A'}")
            
            # Check item_data (main exam data)
            print(f"  - Item data available: {dicom_data.item_data is not None}")
            if dicom_data.item_data:
                print(f"    Item data keys: {list(dicom_data.item_data.keys())[:10]}...")  # First 10 keys
                # Data is nested under 'item' key
                item = dicom_data.item_data.get('item', {})
                if item:
                    print(f"    Item nested data keys: {list(item.keys())[:10]}...")  # First 10 keys
                    if 'prl' in item:
                        prl = item['prl']
                        print(f"    ✓ Exam PRL: x={prl.get('x_deg', 'N/A')}°, y={prl.get('y_deg', 'N/A')}°")
                    else:
                        print(f"    ⚠ No PRL in item_data['item']")
                    
                    if 'fixations' in item:
                        fixations = item['fixations']
                        print(f"    ✓ Fixation targets: {len(fixations)} target(s)")
                        if len(fixations) > 0 and 'center' in fixations[0]:
                            center = fixations[0]['center']
                            print(f"      Target: x={center.get('x_deg', 'N/A')}°, y={center.get('y_deg', 'N/A')}°")
                    else:
                        print(f"    ⚠ No fixation targets in item_data['item']")
                    
                    if 'results' in item:
                        results = item['results']
                        if 'bs' in results:
                            print(f"    ✓ Blind spot (ONH) data available")
                        if 'analysis_results' in results and 'fixation_center_of_mass' in results['analysis_results']:
                            fix_com = results['analysis_results']['fixation_center_of_mass']
                            print(f"    ✓ Fixation COM: x={fix_com.get('x_perc', 'N/A')}, y={fix_com.get('y_perc', 'N/A')}")
                else:
                    print(f"    ⚠ No 'item' key in item_data")
            else:
                print(f"    ⚠ No item_data in DICOM")
            
            # Check fixation_data (tracking points)
            print(f"  - Fixation tracking data available: {dicom_data.fixation_data is not None}")
            if dicom_data.fixation_data:
                if 'points' in dicom_data.fixation_data:
                    points = dicom_data.fixation_data['points']
                    print(f"    ✓ Total fixation points: {len(points)}")
                    # Count filtered points
                    filtered = sum(1 for pt in points if pt.get('tracking_ok', False) and not pt.get('tracking_outlier', True))
                    print(f"    ✓ Filtered points (tracking_ok & !outlier): {filtered}")
                else:
                    print(f"    ⚠ No points array in fixation_data")
            else:
                print(f"    ⚠ No fixation tracking data in DICOM")
        else:
            print("✗ No DICOM data loaded")
        print("="*70 + "\n")
        
        # Load converted files
        detected = auto_detect_files(temp_dir)
        self.var_ir.set(detected['ir'] or "")
        self.var_proj.set(detected['projection'] or "")
        self.var_fix.set(detected['fixation'] or "")
        self.var_layer.set(detected['stim_layer'] or "")
        
        # Update status
        status_lines = [f"✓ DICOM converted: {os.path.basename(dicom_path)}"]
        if detected['ir']:
            status_lines.append(f"✓ IR image: {os.path.basename(detected['ir'])}")
        if detected['projection']:
            status_lines.append(f"✓ Projection: {os.path.basename(detected['projection'])}")
        if detected['fixation']:
            status_lines.append(f"✓ Fixation: {os.path.basename(detected['fixation'])}")
        else:
            status_lines.append("⚠ Fixation: Not available")
        
        self._update_status("\n".join(status_lines))
        messagebox.showinfo("DICOM Loaded", "MAIA 3 DICOM file converted successfully!")
        
        # Auto-render after loading DICOM
        self.render()
    
    def _cleanup_temp_dicom(self):
        """Remove temporary DICOM conversion folder"""
        if self.temp_dicom_dir and os.path.exists(self.temp_dicom_dir):
            try:
                shutil.rmtree(self.temp_dicom_dir)
                self.temp_dicom_dir = None
                self.dicom_data = None  # Clear DICOM data
            except Exception as e:
                print(f"Warning: Could not cleanup temp folder: {e}")
    
    def _auto_detect_files(self):
        """Auto-detect MAIA files in the selected folder"""
        folder = self.var_folder.get()
        if not folder or not os.path.isdir(folder):
            self._update_status("Error: Invalid folder path", error=True)
            return
        
        # Cleanup any previous DICOM conversion
        self._cleanup_temp_dicom()
        self.var_dicom.set("")
        
        detected = auto_detect_files(folder)
        
        # Check if DICOM file found
        if detected['dicom'] and DICOM_SUPPORT:
            # Ask user if they want to load the DICOM
            if messagebox.askyesno("MAIA 3 DICOM Found",
                                  f"Found MAIA 3 DICOM file:\n{os.path.basename(detected['dicom'])}\n\n"
                                  "Would you like to load and convert it?"):
                self._load_dicom(detected['dicom'])
                return
        
        # Update file paths
        self.var_ir.set(detected['ir'] or "")
        self.var_proj.set(detected['projection'] or "")
        self.var_fix.set(detected['fixation'] or "")
        self.var_layer.set(detected['stim_layer'] or "")
        
        # Build status message
        status_lines = []
        if detected['dicom']:
            status_lines.append(f"ℹ DICOM file found: {os.path.basename(detected['dicom'])} (use Browse DICOM to load)")
        
        if detected['ir']:
            status_lines.append(f"✓ IR image: {os.path.basename(detected['ir'])}")
        else:
            status_lines.append("✗ IR image: NOT FOUND (required)")
        
        if detected['projection']:
            status_lines.append(f"✓ Projection: {os.path.basename(detected['projection'])}")
        else:
            status_lines.append("✗ Projection: NOT FOUND (required)")
        
        if detected['fixation']:
            status_lines.append(f"✓ Fixation: {os.path.basename(detected['fixation'])}")
        else:
            status_lines.append("⚠ Fixation: Not found (optional)")
        
        if detected['stim_layer']:
            status_lines.append(f"✓ Stim layer: {os.path.basename(detected['stim_layer'])}")
        else:
            status_lines.append("⚠ Stim layer: Not found (optional)")
        
        self._update_status("\n".join(status_lines))
        
        # Auto-render after loading MAIA 2 files (if both required files found)
        if detected['ir'] and detected['projection']:
            self.render()
    
    def _update_status(self, message: str, error: bool = False):
        """Update status text display"""
        if self.status_text:
            self.status_text.config(state=tk.NORMAL)
            self.status_text.delete(1.0, tk.END)
            self.status_text.insert(1.0, message)
            if error:
                self.status_text.config(fg='red')
            else:
                self.status_text.config(fg='black')
            self.status_text.config(state=tk.DISABLED)

    def _build_widgets(self):
        main = ttk.Frame(self.root, padding=8)
        main.pack(fill=tk.BOTH, expand=True)

        # Folder selection
        folder_frame = ttk.LabelFrame(main, text="Data Source", padding=6)
        folder_frame.pack(fill=tk.X, pady=(0, 6))
        
        # MAIA 2 folder selection
        folder_row = ttk.Frame(folder_frame)
        folder_row.pack(fill=tk.X, pady=2)
        ttk.Label(folder_row, text="MAIA 2 Folder:", width=14).pack(side=tk.LEFT)
        folder_entry = ttk.Entry(folder_row, textvariable=self.var_folder, width=50)
        folder_entry.pack(side=tk.LEFT, padx=4, fill=tk.X, expand=True)
        ttk.Button(folder_row, text="Browse Folder", command=self._browse_folder).pack(side=tk.LEFT, padx=4)
        ttk.Button(folder_row, text="Auto-Detect", command=self._auto_detect_files).pack(side=tk.LEFT)
        
        # MAIA 3 DICOM selection
        dicom_row = ttk.Frame(folder_frame)
        dicom_row.pack(fill=tk.X, pady=2)
        ttk.Label(dicom_row, text="MAIA 3 DICOM:", width=14).pack(side=tk.LEFT)
        dicom_entry = ttk.Entry(dicom_row, textvariable=self.var_dicom, width=50, state='readonly')
        dicom_entry.pack(side=tk.LEFT, padx=4, fill=tk.X, expand=True)
        dicom_btn = ttk.Button(dicom_row, text="Browse DICOM", command=self._browse_dicom)
        dicom_btn.pack(side=tk.LEFT, padx=4)
        if not DICOM_SUPPORT:
            dicom_btn.config(state=tk.DISABLED)
        
        # DICOM options row
        dicom_opts_row = ttk.Frame(folder_frame)
        dicom_opts_row.pack(fill=tk.X, pady=2)
        ttk.Checkbutton(dicom_opts_row, text="Crop DICOM to 1024x1024", 
                       variable=self.var_crop_dicom, command=self._on_dicom_option_change).pack(side=tk.LEFT, padx=(14, 10))
        ttk.Checkbutton(dicom_opts_row, text="Use Fundus Image", 
                       variable=self.var_use_fundus, command=self._on_dicom_option_change).pack(side=tk.LEFT, padx=10)

        # Status display
        status_frame = ttk.Frame(folder_frame)
        status_frame.pack(fill=tk.X, pady=(6, 0))
        self.status_text = tk.Text(status_frame, height=5, wrap=tk.WORD)
        self.status_text.pack(fill=tk.X)
        self.status_text.config(state=tk.DISABLED)

        # Detected files (read-only display)
        files = ttk.LabelFrame(main, text="Detected Files", padding=6)
        files.pack(fill=tk.X)
        self._row_file_display(files, "IR image", self.var_ir).pack(fill=tk.X, pady=2)
        self._row_file_display(files, "Projection", self.var_proj).pack(fill=tk.X, pady=2)
        self._row_file_display(files, "Fixation", self.var_fix).pack(fill=tk.X, pady=2)
        self._row_file_display(files, "Stim layer", self.var_layer).pack(fill=tk.X, pady=2)

        # Options - with scrollable frame
        opts_frame = ttk.LabelFrame(main, text="Options", padding=6)
        opts_frame.pack(fill=tk.X, pady=6)
        
        # Create canvas and scrollbar for scrollable options (horizontal)
        opts_canvas = tk.Canvas(opts_frame, height=150, highlightthickness=0)
        opts_scrollbar = ttk.Scrollbar(opts_frame, orient="horizontal", command=opts_canvas.xview)
        opts_scrollable = ttk.Frame(opts_canvas)
        
        opts_scrollable.bind(
            "<Configure>",
            lambda e: opts_canvas.configure(scrollregion=opts_canvas.bbox("all"))
        )
        
        opts_canvas.create_window((0, 0), window=opts_scrollable, anchor="nw")
        opts_canvas.configure(xscrollcommand=opts_scrollbar.set)
        
        opts_canvas.pack(side="top", fill="both", expand=True)
        opts_scrollbar.pack(side="bottom", fill="x")
        
        # Enable mousewheel scrolling (horizontal with Shift key)
        def _on_mousewheel(event):
            opts_canvas.xview_scroll(int(-1*(event.delta/120)), "units")
        def _on_shift_mousewheel(event):
            opts_canvas.xview_scroll(int(-1*(event.delta/120)), "units")
        opts_canvas.bind_all("<Shift-MouseWheel>", _on_shift_mousewheel)
        
        # Use opts_scrollable instead of opts for all child widgets
        opts = opts_scrollable
        
        # Row 1: Display options - Test points and overlays
        row1 = ttk.Frame(opts)
        row1.pack(fill=tk.X, pady=2)
        ttk.Checkbutton(row1, text="Show Thresholds", variable=self.var_show_dots, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        ttk.Checkbutton(row1, text="Display Threshold Values", variable=self.var_show_values, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        ttk.Checkbutton(row1, text="Show Blind Spot", variable=self.var_show_blind_spot, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        ttk.Checkbutton(row1, text="MAIA 2 BBox", variable=self.var_show_maia2_bbox, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        ttk.Checkbutton(row1, text="Ignore PRL", variable=self.var_ignore_prl, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        
        # Row 1b: DICOM-specific display options (PRLs and fixation)
        row1b = ttk.Frame(opts)
        row1b.pack(fill=tk.X, pady=2)
        ttk.Checkbutton(row1b, text="Show PRLs", variable=self.var_show_prls, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        ttk.Checkbutton(row1b, text="Show Fixation Target", variable=self.var_show_fixation_target, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        ttk.Checkbutton(row1b, text="Show Filtered Fixation", variable=self.var_show_filtered_fixation, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        ttk.Checkbutton(row1b, text="Show All Fixation", variable=self.var_show_all_fixation, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        ttk.Checkbutton(row1b, text="Show DICOM Info", variable=self.var_show_dicom_info, command=self._auto_render).pack(side=tk.LEFT, padx=8)

        # Row 2: Stim layer alpha
        row2 = ttk.Frame(opts)
        row2.pack(fill=tk.X, pady=4)
        ttk.Label(row2, text="Stim layer alpha").pack(side=tk.LEFT)
        self.alpha_scale = ttk.Scale(row2, from_=0.0, to=1.0, orient=tk.HORIZONTAL, variable=self.var_alpha, length=200, command=self._on_alpha_change)
        self.alpha_scale.pack(side=tk.LEFT, padx=6)
        ttk.Checkbutton(row2, text="Show Stim Layer", variable=self.var_show_stim_layer, command=self._auto_render).pack(side=tk.LEFT, padx=8)
        
        # Row 3: Save and Zoom buttons
        row3 = ttk.Frame(opts)
        row3.pack(fill=tk.X, pady=4)
        save_btn = ttk.Button(row3, text="Save PNG", command=self.save_png)
        save_btn.pack(side=tk.LEFT, padx=(0, 10))
        
        reset_zoom_btn = ttk.Button(row3, text="Reset Zoom", command=self._reset_zoom)
        reset_zoom_btn.pack(side=tk.LEFT, padx=5)
        
        popout_btn = ttk.Button(row3, text="Pop Out Preview", command=self._popout_preview)
        popout_btn.pack(side=tk.LEFT, padx=5)
        
        zoom_label = ttk.Label(row3, text="Zoom: 100%")
        zoom_label.pack(side=tk.LEFT, padx=10)
        self.zoom_label = zoom_label  # Store reference for updates
        
        # Make buttons styled
        style = ttk.Style()
        style.configure('Action.TButton', padding=6)
        save_btn.configure(style='Action.TButton')
        reset_zoom_btn.configure(style='Action.TButton')
        popout_btn.configure(style='Action.TButton')

        # Figure canvas
        self.canvas_frame = ttk.LabelFrame(main, text="Preview", padding=6)
        self.canvas_frame.pack(fill=tk.BOTH, expand=True)
        
        # Create figure with tight layout and black background
        self.fig, self.ax = plt.subplots(figsize=(6, 6), facecolor='black')
        # Use tight_layout to maximize space while maintaining aspect ratio
        self.fig.tight_layout(pad=0)
        self.ax.set_facecolor('black')  # Black background for axes
        
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.canvas_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self.canvas.get_tk_widget().config(bg='black')  # Black canvas background
        
        # Bind mouse wheel for zoom (on the canvas widget)
        self.canvas.mpl_connect('scroll_event', self._on_canvas_scroll)
    
    def _setup_auto_render_callbacks(self):
        """Setup callbacks for auto-rendering"""
        # No additional callbacks needed - checkboxes and slider have command parameter
        pass
    
    def _popout_preview(self):
        """Pop out the preview into a separate maximized window"""
        if self.popout_window is not None and self.popout_window.winfo_exists():
            # If already popped out, bring to front
            self.popout_window.lift()
            self.popout_window.focus_force()
            return
        
        # Create new top-level window
        self.popout_window = tk.Toplevel(self.root)
        self.popout_window.title("MAIA Preview - Pop Out")
        self.popout_window.geometry("1200x900")
        
        # Maximize the window
        self.popout_window.state('zoomed')
        
        # Set black background
        self.popout_window.configure(bg='black')
        
        # Create new figure for pop-out
        popout_fig, popout_ax = plt.subplots(figsize=(12, 12), facecolor='black')
        popout_fig.tight_layout(pad=0)
        popout_ax.set_facecolor('black')
        
        # Create canvas in pop-out window
        popout_canvas = FigureCanvasTkAgg(popout_fig, master=self.popout_window)
        popout_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        popout_canvas.get_tk_widget().config(bg='black')
        
        # Bind mouse wheel for zoom in pop-out
        def on_popout_scroll(event):
            if event.inaxes != popout_ax:
                return
            
            mouse_x = event.xdata
            mouse_y = event.ydata
            
            if mouse_x is None or mouse_y is None:
                return
            
            xlim = popout_ax.get_xlim()
            ylim = popout_ax.get_ylim()
            
            zoom_factor = 1.2 if event.button == 'up' else 0.8
            new_zoom = self.zoom_level * zoom_factor
            new_zoom = max(0.1, min(10.0, new_zoom))
            
            if 0.95 <= new_zoom <= 1.05:
                new_zoom = 1.0
            
            self.zoom_level = new_zoom
            
            img_width = xlim[1]
            img_height = ylim[0]
            
            self.zoom_center_x = mouse_x / img_width if img_width > 0 else 0.5
            self.zoom_center_y = mouse_y / img_height if img_height > 0 else 0.5
            
            self._update_zoom_label()
            self._render_to_axes(popout_ax, popout_canvas)
        
        popout_canvas.mpl_connect('scroll_event', on_popout_scroll)
        
        # Render current view to pop-out
        self._render_to_axes(popout_ax, popout_canvas)
        
        # Handle window close
        def on_close():
            plt.close(popout_fig)
            self.popout_window.destroy()
            self.popout_window = None
        
        self.popout_window.protocol("WM_DELETE_WINDOW", on_close)
    
    def _render_to_axes(self, ax, canvas):
        """Render current view to specified axes and canvas"""
        ir_path = self.var_ir.get()
        proj_path = self.var_proj.get()
        
        if not ir_path or not os.path.exists(ir_path):
            return
        if not proj_path or not os.path.exists(proj_path):
            return
        
        fix_path = self.var_fix.get() if self.var_fix.get() and os.path.exists(self.var_fix.get()) else None
        layer_path = self.var_layer.get() if self.var_layer.get() and os.path.exists(self.var_layer.get()) else None
        
        try:
            ax.clear()
            overlay(
                ir_img_path=ir_path,
                projection_xml=proj_path,
                fixation_xml=fix_path,
                stim_layer_path=layer_path,
                offset_x_pix=float(self.var_offset_x.get()),
                offset_y_pix=float(self.var_offset_y.get()),
                flip_x=bool(self.var_flip_x.get()),
                flip_y=bool(self.var_flip_y_inv.get()),
                alpha_stim_layer=float(self.var_alpha.get()),
                ignore_prl=bool(self.var_ignore_prl.get()),
                save_path=None,
                ax=ax,
                show_values=bool(self.var_show_values.get()),
                show_maia2_bbox=bool(self.var_show_maia2_bbox.get()),
                show_dots=bool(self.var_show_dots.get()),
                show_stim_layer=bool(self.var_show_stim_layer.get()),
                show_blind_spot=bool(self.var_show_blind_spot.get()),
                show_prls=bool(self.var_show_prls.get()),
                show_fixation_target=bool(self.var_show_fixation_target.get()),
                show_filtered_fixation=bool(self.var_show_filtered_fixation.get()),
                show_all_fixation=bool(self.var_show_all_fixation.get()),
                dicom_data=self.dicom_data,
            )
            
            if self.zoom_level != 1.0:
                xlim = ax.get_xlim()
                ylim = ax.get_ylim()
                
                img_width = xlim[1] - xlim[0]
                img_height = ylim[0] - ylim[1]
                
                zoom_width = img_width / self.zoom_level
                zoom_height = img_height / self.zoom_level
                
                center_x = self.zoom_center_x * img_width
                center_y = self.zoom_center_y * img_height
                
                new_x_min = center_x - zoom_width / 2
                new_x_max = center_x + zoom_width / 2
                new_y_min = center_y - zoom_height / 2
                new_y_max = center_y + zoom_height / 2
                
                new_x_min = max(xlim[0], new_x_min)
                new_x_max = min(xlim[1], new_x_max)
                new_y_min = max(ylim[1], new_y_min)
                new_y_max = min(ylim[0], new_y_max)
                
                ax.set_xlim(new_x_min, new_x_max)
                ax.set_ylim(new_y_max, new_y_min)
            
            canvas.draw()
        except Exception as e:
            print(f"Error rendering to axes: {e}")
    
    def _reset_zoom(self):
        """Reset zoom to fit-to-window (default behavior)"""
        self.zoom_level = 1.0
        self.zoom_center_x = 0.5
        self.zoom_center_y = 0.5
        self._update_zoom_label()
        if self.auto_render_enabled:
            self.render()
    
    def _update_zoom_label(self):
        """Update the zoom percentage label"""
        if hasattr(self, 'zoom_label'):
            self.zoom_label.config(text=f"Zoom: {int(self.zoom_level * 100)}%")
    
    def _apply_zoom(self):
        """Apply zoom to the current axis view"""
        # Get current full image limits (set by overlay function)
        xlim = self.ax.get_xlim()
        ylim = self.ax.get_ylim()
        
        # Full image dimensions
        img_width = xlim[1] - xlim[0]
        img_height = ylim[0] - ylim[1]  # ylim is inverted (h, 0)
        
        # Calculate zoomed view size
        zoom_width = img_width / self.zoom_level
        zoom_height = img_height / self.zoom_level
        
        # Calculate center point in data coordinates
        center_x = self.zoom_center_x * img_width
        center_y = self.zoom_center_y * img_height
        
        # Calculate new limits centered on zoom point
        new_x_min = center_x - zoom_width / 2
        new_x_max = center_x + zoom_width / 2
        new_y_min = center_y - zoom_height / 2
        new_y_max = center_y + zoom_height / 2
        
        # Clamp to image boundaries
        new_x_min = max(xlim[0], new_x_min)
        new_x_max = min(xlim[1], new_x_max)
        new_y_min = max(ylim[1], new_y_min)
        new_y_max = min(ylim[0], new_y_max)
        
        # Apply new limits
        self.ax.set_xlim(new_x_min, new_x_max)
        self.ax.set_ylim(new_y_max, new_y_min)  # Inverted for image coordinates
    
    def _on_canvas_scroll(self, event):
        """Handle mouse wheel scroll for zoom"""
        if event.inaxes != self.ax:
            return
        
        # Get mouse position in data coordinates
        mouse_x = event.xdata
        mouse_y = event.ydata
        
        if mouse_x is None or mouse_y is None:
            return
        
        # Get current axis limits
        xlim = self.ax.get_xlim()
        ylim = self.ax.get_ylim()
        
        # Calculate current view size
        x_range = xlim[1] - xlim[0]
        y_range = ylim[1] - ylim[0]
        
        # Zoom factor per scroll
        zoom_factor = 1.2 if event.button == 'up' else 0.8
        
        # Update zoom level
        new_zoom = self.zoom_level * zoom_factor
        
        # Limit zoom range (10% to 1000%)
        new_zoom = max(0.1, min(10.0, new_zoom))
        
        # If zoom would go back to ~1.0, snap to exactly 1.0 (fit to window)
        if 0.95 <= new_zoom <= 1.05:
            new_zoom = 1.0
        
        self.zoom_level = new_zoom
        
        # Calculate zoom center relative to image (0-1)
        # Note: ylim is inverted (h, 0) so we need to flip y
        img_width = xlim[1]  # Assuming xlim is (0, width)
        img_height = ylim[0]  # Assuming ylim is (height, 0)
        
        self.zoom_center_x = mouse_x / img_width if img_width > 0 else 0.5
        self.zoom_center_y = mouse_y / img_height if img_height > 0 else 0.5
        
        self._update_zoom_label()
        
        # Re-render with new zoom
        if self.auto_render_enabled:
            self.render()
    
    def _auto_render(self):
        """Auto-render if enabled and files are loaded"""
        if self.auto_render_enabled:
            self.render()
    
    def _on_alpha_change(self, value):
        """Handle real-time alpha slider changes"""
        if self.auto_render_enabled:
            self.render()

    def render(self):
        # Check required files
        ir_path = self.var_ir.get()
        proj_path = self.var_proj.get()
        
        if not ir_path or not os.path.exists(ir_path):
            messagebox.showerror("Error", "IR image not found. Please select a valid folder.")
            return
        
        if not proj_path or not os.path.exists(proj_path):
            messagebox.showerror("Error", "projection.xml not found. Please select a valid folder.")
            return
        
        # Get optional files
        fix_path = self.var_fix.get() if self.var_fix.get() and os.path.exists(self.var_fix.get()) else None
        layer_path = self.var_layer.get() if self.var_layer.get() and os.path.exists(self.var_layer.get()) else None
        
        # Warn about missing optional files
        warnings = []
        if not fix_path:
            warnings.append("Fixation targets file not found (optional)")
        if not layer_path:
            warnings.append("Stim layer file not found (optional)")
        
        if warnings:
            print("Warnings:", "; ".join(warnings))
        
        try:
            self.ax.clear()
            overlay(
                ir_img_path=ir_path,
                projection_xml=proj_path,
                fixation_xml=fix_path,
                stim_layer_path=layer_path,
                offset_x_pix=float(self.var_offset_x.get()),
                offset_y_pix=float(self.var_offset_y.get()),
                flip_x=bool(self.var_flip_x.get()),
                flip_y=bool(self.var_flip_y_inv.get()),
                alpha_stim_layer=float(self.var_alpha.get()),
                ignore_prl=bool(self.var_ignore_prl.get()),
                save_path=None,
                ax=self.ax,
                show_values=bool(self.var_show_values.get()),
                show_maia2_bbox=bool(self.var_show_maia2_bbox.get()),
                show_dots=bool(self.var_show_dots.get()),
                show_stim_layer=bool(self.var_show_stim_layer.get()),
                show_blind_spot=bool(self.var_show_blind_spot.get()),
                show_prls=bool(self.var_show_prls.get()),
                show_fixation_target=bool(self.var_show_fixation_target.get()),
                show_filtered_fixation=bool(self.var_show_filtered_fixation.get()),
                show_all_fixation=bool(self.var_show_all_fixation.get()),
                dicom_data=self.dicom_data,
            )
            # Add DICOM info overlay if available and enabled
            if self.dicom_data and bool(self.var_show_dicom_info.get()):
                self._add_dicom_info_overlay()
            
            # Apply zoom if not at default (1.0 = fit to window)
            if self.zoom_level != 1.0:
                self._apply_zoom()
            
            self.canvas.draw()
            
            # Enable auto-render after first successful render
            if not self.auto_render_enabled:
                self.auto_render_enabled = True
            
            if warnings and not self.auto_render_enabled:
                # Only show warnings on manual render, not auto-render
                messagebox.showwarning("Render Complete", "Render successful with warnings:\n" + "\n".join(warnings))
        except Exception as e:
            messagebox.showerror("Render error", str(e))
    
    def _format_dicom_info_text(self) -> str:
        """Format DICOM information as text string"""
        if not self.dicom_data:
            return ""
        
        data = self.dicom_data
        
        # Format patient name
        patient_name = data.patient.name if data.patient.name else "N/A"
        # Split name if it contains "^" separator (DICOM format: Last^First)
        if "^" in patient_name:
            parts = patient_name.split("^")
            first_name = parts[1] if len(parts) > 1 else ""
            last_name = parts[0] if len(parts) > 0 else ""
            patient_name = f"{first_name} {last_name}".strip()
        
        # Format gender
        gender = data.patient.sex if data.patient.sex else "N/A"
        
        # Format DOB
        dob = data.patient.birth_date if data.patient.birth_date else "N/A"
        if dob and len(dob) == 8:  # Format YYYYMMDD to YYYY-MM-DD
            dob = f"{dob[0:4]}-{dob[4:6]}-{dob[6:8]}"
        
        # Format exam date/time
        exam_datetime = "N/A"
        if data.study_date and data.study_time:
            date_str = data.study_date
            time_str = data.study_time
            if len(date_str) == 8 and len(time_str) >= 6:
                exam_datetime = f"{date_str[0:4]}-{date_str[4:6]}-{date_str[6:8]} {time_str[0:2]}:{time_str[2:4]}"
        
        # Type (hardcoded for perimetry)
        exam_type = "Perimetry - Root"
        
        # Background luminance
        background = f"{data.background_luminance:.1f} cd/m²"
        if data.background_luminance == 4.0:
            background += " (Mesopic)"
        elif data.background_luminance < 1.0:
            background += " (Scotopic)"
        else:
            background += " (Photopic)"
        
        # Pattern - calculate from field extent and number of test points
        num_points = len(data.test_points)
        pattern = f"{data.field_horizontal_extent:.0f}° (Standard) {num_points}/{num_points}"
        
        # Strategy (typically 4-2 for MAIA, but not directly in DICOM)
        strategy = "4-2"  # Standard MAIA strategy
        
        # Duration
        duration_sec = int(data.test_duration)
        duration_min = duration_sec // 60
        duration_sec_rem = duration_sec % 60
        duration = f"{duration_min:02d}:{duration_sec_rem:02d}"
        
        # Average pupil size
        pupil_size = f"{data.pupil_size_mm:.1f} mm" if data.pupil_size_mm else "N/A"
        
        # Fovea sensitivity
        fovea_sens = f"{data.foveal_sensitivity:.1f} dB" if data.foveal_sensitivity_measured and data.foveal_sensitivity else "N/A"
        
        # False positive
        false_pos = f"{data.false_positives:.1f}%" if data.false_positives is not None else "N/A"
        
        # Blind spot - calculate from fixation data
        blind_spot = "N/A"
        if data.blind_spot_localized:
            # Count blind spot test points (typically 7 for MAIA)
            blind_spot = "0/7"  # Default if not available in data
        
        # Build info text
        info_lines = [
            f"Name: {patient_name}",
            f"Gender: {gender}  DOB: {dob}",
            f"Exam: {exam_datetime}",
            f"Type: {exam_type}",
            f"Background: {background}",
            f"Pattern: {pattern}",
            f"Strategy: {strategy}",
            f"Duration: {duration}",
            f"Avg Pupil: {pupil_size}",
            f"Fovea Sens: {fovea_sens}",
            f"False Pos: {false_pos}",
            f"BS-Blind Spot: {blind_spot}",
        ]
        
        return "\n".join(info_lines)
    
    def _add_dicom_info_overlay(self):
        """Add DICOM information text overlay to the current plot"""
        info_text = self._format_dicom_info_text()
        if not info_text:
            return
        
        # Add text box to upper left corner
        text_props = dict(
            boxstyle='round,pad=0.5',
            facecolor='white',
            alpha=0.85,
            edgecolor='gray',
            linewidth=1
        )
        
        # Add text annotation to current axes
        self.info_text_obj = self.ax.text(
            0.02, 0.98,  # Position in axes coordinates (top-left)
            info_text,
            transform=self.ax.transAxes,
            fontsize=8,
            verticalalignment='top',
            horizontalalignment='left',
            bbox=text_props,
            family='monospace',
            zorder=1000  # Ensure it's on top
        )
    
    def _add_dicom_info_to_axes(self, ax):
        """Add DICOM information text overlay to specified axes"""
        info_text = self._format_dicom_info_text()
        if not info_text:
            return
        
        # Add text box to upper left corner
        text_props = dict(
            boxstyle='round,pad=0.5',
            facecolor='white',
            alpha=0.85,
            edgecolor='gray',
            linewidth=1
        )
        
        # Add text annotation to specified axes
        ax.text(
            0.02, 0.98,  # Position in axes coordinates (top-left)
            info_text,
            transform=ax.transAxes,
            fontsize=8,
            verticalalignment='top',
            horizontalalignment='left',
            bbox=text_props,
            family='monospace',
            zorder=1000  # Ensure it's on top
        )

    def save_png(self):
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")])
        if not path:
            return
        try:
            # Validate required files
            ir_path = self.var_ir.get()
            proj_path = self.var_proj.get()
            
            if not ir_path or not os.path.exists(ir_path):
                messagebox.showerror("Error", "No IR image loaded")
                return
            if not proj_path or not os.path.exists(proj_path):
                messagebox.showerror("Error", "No projection file loaded")
                return
            
            # Get optional files
            fix_path = self.var_fix.get() if self.var_fix.get() and os.path.exists(self.var_fix.get()) else None
            layer_path = self.var_layer.get() if self.var_layer.get() and os.path.exists(self.var_layer.get()) else None
            
            # Read image dimensions
            from PIL import Image
            img = Image.open(ir_path)
            img_width, img_height = img.size
            
            # Create temporary figure sized for exact pixel output
            # Figure size in inches = pixels / DPI, we'll use DPI=100
            dpi = 100
            fig_width = img_width / dpi
            fig_height = img_height / dpi
            
            temp_fig, temp_ax = plt.subplots(figsize=(fig_width, fig_height), dpi=dpi)
            
            # Remove all margins and padding
            temp_fig.subplots_adjust(left=0, right=1, top=1, bottom=0, wspace=0, hspace=0)
            temp_ax.set_position([0, 0, 1, 1])  # Fill entire figure
            
            # Render overlay directly to temp figure
            overlay(
                ir_img_path=ir_path,
                projection_xml=proj_path,
                fixation_xml=fix_path,
                stim_layer_path=layer_path,
                offset_x_pix=float(self.var_offset_x.get()),
                offset_y_pix=float(self.var_offset_y.get()),
                flip_x=bool(self.var_flip_x.get()),
                flip_y=bool(self.var_flip_y_inv.get()),
                alpha_stim_layer=float(self.var_alpha.get()),
                ignore_prl=bool(self.var_ignore_prl.get()),
                save_path=None,
                ax=temp_ax,
                show_values=bool(self.var_show_values.get()),
                show_maia2_bbox=bool(self.var_show_maia2_bbox.get()),
                show_dots=bool(self.var_show_dots.get()),
                show_stim_layer=bool(self.var_show_stim_layer.get()),
                show_blind_spot=bool(self.var_show_blind_spot.get()),
                show_prls=bool(self.var_show_prls.get()),
                show_fixation_target=bool(self.var_show_fixation_target.get()),
                show_filtered_fixation=bool(self.var_show_filtered_fixation.get()),
                show_all_fixation=bool(self.var_show_all_fixation.get()),
                dicom_data=self.dicom_data,
            )
            
            # Add DICOM info overlay if available and enabled
            if self.dicom_data and bool(self.var_show_dicom_info.get()):
                self._add_dicom_info_to_axes(temp_ax)
            
            # Save with exact dimensions (no padding, no borders)
            # Don't use bbox_inches='tight' as it can add unwanted margins
            temp_fig.savefig(path, dpi=dpi, pad_inches=0)
            plt.close(temp_fig)
            
            messagebox.showinfo("Saved", f"Saved overlay to: {path}\nResolution: {img_width}x{img_height}px")
        except Exception as e:
            messagebox.showerror("Save error", str(e))
            import traceback
            traceback.print_exc()


def run_gui():
    root = tk.Tk()
    MaiaGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
