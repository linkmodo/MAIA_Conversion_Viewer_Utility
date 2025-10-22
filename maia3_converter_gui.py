"""
MAIA 3 to MAIA 2 Converter - GUI Application
Converts MAIA 3 DICOM files to MAIA 2 compatible XML and image format
"""

import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
from typing import Optional
import threading

from maia3_dicom_reader import MAIA3DICOMReader, MAIA3ImageReader
from maia2_exporter import MAIA2Exporter

# Import viewer components
try:
    from maia_projection_viewer import MaiaGUI
    VIEWER_AVAILABLE = True
except ImportError:
    VIEWER_AVAILABLE = False


class MAIA3ConverterGUI:
    """GUI for MAIA 3 to MAIA 2 converter"""
    
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("MAIA 3 to MAIA 2 Converter & Viewer")
        self.root.geometry("1000x850")
        
        # Detect DPI and scale fonts
        self._setup_dpi_scaling()
        
        # Variables
        self.var_dicom_path = tk.StringVar()
        self.var_output_dir = tk.StringVar(value="")  # Empty by default
        
        # Device information variables (will be populated from DICOM)
        self.var_machine_id = tk.StringVar()
        self.var_sw_version = tk.StringVar()
        self.var_hw_version = tk.StringVar()
        self.var_fw_version = tk.StringVar()
        self.var_manufacturer = tk.StringVar()
        self.var_model_name = tk.StringVar()
        self.var_device_serial = tk.StringVar()
        
        # PHI editing variables
        self.var_first_name = tk.StringVar()
        self.var_last_name = tk.StringVar()
        self.var_patient_id = tk.StringVar()
        self.var_dob = tk.StringVar()
        self.var_gender = tk.StringVar()
        
        # Store original DICOM data
        self.dicom_data = None
        
        # Font size control
        self.var_font_size = tk.IntVar(value=14)
        
        self._build_ui()
        
        # Apply initial font size
        self._update_font_size()
    
    def _setup_dpi_scaling(self):
        """Setup DPI-aware font scaling"""
        try:
            # Get DPI scaling factor
            dpi = self.root.winfo_fpixels('1i')
            scale_factor = dpi / 96.0  # 96 DPI is standard
            
            # Base font sizes
            base_size = 14
            title_size = 18
            
            # Scale fonts
            scaled_size = int(base_size * scale_factor)
            scaled_title = int(title_size * scale_factor)
            
            # Apply scaled fonts to ALL tkinter elements
            default_font = ('Segoe UI', scaled_size)
            title_font = ('Arial', scaled_title, 'bold')
            
            # Apply to all widget types
            self.root.option_add('*Font', default_font)
            self.root.option_add('*TLabel*Font', default_font)
            self.root.option_add('*TButton*Font', default_font)
            self.root.option_add('*TCheckbutton*Font', default_font)
            self.root.option_add('*TEntry*Font', default_font)
            self.root.option_add('*TCombobox*Font', default_font)
            self.root.option_add('*TNotebook*Font', default_font)
            self.root.option_add('*TNotebook.Tab*Font', default_font)
            self.root.option_add('*TLabelframe*Font', default_font)
            self.root.option_add('*TLabelframe.Label*Font', default_font)
            self.root.option_add('*Text*Font', ('Consolas', scaled_size))
            
            # Store for later use
            self.scaled_font = default_font
            self.scaled_title_font = title_font
        except:
            # Fallback to default fonts
            self.scaled_font = ('Segoe UI', 14)
            self.scaled_title_font = ('Arial', 18, 'bold')
        
    def _build_ui(self):
        """Build the user interface"""
        
        # Main container with notebook (tabs)
        main_frame = ttk.Frame(self.root, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Create notebook for tabs
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        
        # Tab 1: Converter
        converter_tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(converter_tab, text="Converter")
        
        # Tab 2: Viewer (if available)
        if VIEWER_AVAILABLE:
            viewer_tab = ttk.Frame(self.notebook, padding=10)
            self.notebook.add(viewer_tab, text="Projection Viewer")
            self._build_viewer_tab(viewer_tab)
        
        # Tab 3: Settings
        settings_tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(settings_tab, text="Settings")
        self._build_settings_tab(settings_tab)
        
        # Build converter tab content
        self._build_converter_tab(converter_tab)
    
    def _update_font_size(self):
        """Update the global font size"""
        try:
            new_size = self.var_font_size.get()
            if new_size < 8 or new_size > 32:
                return
            
            # Get DPI scaling factor
            dpi = self.root.winfo_fpixels('1i')
            scale_factor = dpi / 96.0
            
            # Calculate scaled sizes
            scaled_size = int(new_size * scale_factor)
            scaled_title = int((new_size + 4) * scale_factor)  # Title is 4pt larger
            
            # Update fonts
            default_font = ('Segoe UI', scaled_size)
            title_font = ('Arial', scaled_title, 'bold')
            text_font = ('Consolas', scaled_size)
            
            # Store for later use
            self.scaled_font = default_font
            self.scaled_title_font = title_font
            
            # Update ttk Style for all widget types
            style = ttk.Style()
            style.configure('TLabel', font=default_font)
            style.configure('TButton', font=default_font)
            style.configure('TCheckbutton', font=default_font)
            style.configure('TEntry', font=default_font)
            style.configure('TCombobox', font=default_font)
            style.configure('TLabelframe', font=default_font)
            style.configure('TLabelframe.Label', font=default_font)
            style.configure('TNotebook', font=default_font)
            style.configure('TNotebook.Tab', font=default_font)
            
            # Recursively update all existing widgets
            self._update_widget_fonts(self.root, default_font, text_font)
            
        except Exception as e:
            print(f"Error updating font size: {e}")
    
    def _update_widget_fonts(self, widget, default_font, text_font):
        """Recursively update fonts for all widgets"""
        try:
            # Update the widget's font if it has one
            widget_class = widget.winfo_class()
            
            if widget_class == 'Text':
                widget.configure(font=text_font)
            elif widget_class in ('TLabel', 'TButton', 'TCheckbutton', 'TEntry', 'TCombobox', 'Label', 'Button', 'Entry'):
                try:
                    widget.configure(font=default_font)
                except:
                    pass
            
            # Recursively update children
            for child in widget.winfo_children():
                self._update_widget_fonts(child, default_font, text_font)
                
        except:
            pass
    
    def _build_converter_tab(self, parent):
        """Build the converter tab content"""
        
        # Title
        title_label = ttk.Label(parent, text="MAIA 3 DICOM to MAIA 2 XML Converter", 
                               font=self.scaled_title_font)
        title_label.pack(pady=(0, 10))
        
        # Input section
        input_frame = ttk.LabelFrame(parent, text="Input DICOM File", padding=10)
        input_frame.pack(fill=tk.X, pady=5)
        
        dicom_entry = ttk.Entry(input_frame, textvariable=self.var_dicom_path, width=70)
        dicom_entry.pack(side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True)
        
        browse_btn = ttk.Button(input_frame, text="Browse...", command=self._browse_dicom)
        browse_btn.pack(side=tk.LEFT)
        
        # Output section
        output_frame = ttk.LabelFrame(parent, text="Output Directory", padding=10)
        output_frame.pack(fill=tk.X, pady=5)
        
        output_entry = ttk.Entry(output_frame, textvariable=self.var_output_dir, width=70)
        output_entry.pack(side=tk.LEFT, padx=(0, 5), fill=tk.X, expand=True)
        
        output_browse_btn = ttk.Button(output_frame, text="Browse...", command=self._browse_output)
        output_browse_btn.pack(side=tk.LEFT)
        
        # PHI Editing section
        phi_frame = ttk.LabelFrame(parent, text="Patient Information (Optional - Edit to Modify PHI)", padding=10)
        phi_frame.pack(fill=tk.X, pady=5)
        
        # Row 1: First Name, Last Name
        phi_row1 = ttk.Frame(phi_frame)
        phi_row1.pack(fill=tk.X, pady=2)
        ttk.Label(phi_row1, text="First Name:", width=15).pack(side=tk.LEFT)
        ttk.Entry(phi_row1, textvariable=self.var_first_name, width=25).pack(side=tk.LEFT, padx=5)
        ttk.Label(phi_row1, text="Last Name:", width=15).pack(side=tk.LEFT, padx=(20, 0))
        ttk.Entry(phi_row1, textvariable=self.var_last_name, width=25).pack(side=tk.LEFT, padx=5)
        
        # Row 2: Patient ID, DOB
        phi_row2 = ttk.Frame(phi_frame)
        phi_row2.pack(fill=tk.X, pady=2)
        ttk.Label(phi_row2, text="Patient ID:", width=15).pack(side=tk.LEFT)
        ttk.Entry(phi_row2, textvariable=self.var_patient_id, width=25).pack(side=tk.LEFT, padx=5)
        ttk.Label(phi_row2, text="Date of Birth:", width=15).pack(side=tk.LEFT, padx=(20, 0))
        ttk.Entry(phi_row2, textvariable=self.var_dob, width=25).pack(side=tk.LEFT, padx=5)
        
        # Row 3: Gender
        phi_row3 = ttk.Frame(phi_frame)
        phi_row3.pack(fill=tk.X, pady=2)
        ttk.Label(phi_row3, text="Gender:", width=15).pack(side=tk.LEFT)
        gender_combo = ttk.Combobox(phi_row3, textvariable=self.var_gender, width=23, 
                                     values=["M", "F", "O", ""], state="readonly")
        gender_combo.pack(side=tk.LEFT, padx=5)
        
        # Device Information section
        device_frame = ttk.LabelFrame(parent, text="Device Information (Optional - Edit to Modify)", padding=10)
        device_frame.pack(fill=tk.X, pady=5)
        
        # Row 1: Manufacturer, Model Name
        dev_row1 = ttk.Frame(device_frame)
        dev_row1.pack(fill=tk.X, pady=2)
        ttk.Label(dev_row1, text="Manufacturer:", width=15).pack(side=tk.LEFT)
        ttk.Entry(dev_row1, textvariable=self.var_manufacturer, width=25).pack(side=tk.LEFT, padx=5)
        ttk.Label(dev_row1, text="Model Name:", width=15).pack(side=tk.LEFT, padx=(20, 0))
        ttk.Entry(dev_row1, textvariable=self.var_model_name, width=25).pack(side=tk.LEFT, padx=5)
        
        # Row 2: Machine ID, Device Serial
        dev_row2 = ttk.Frame(device_frame)
        dev_row2.pack(fill=tk.X, pady=2)
        ttk.Label(dev_row2, text="Machine ID:", width=15).pack(side=tk.LEFT)
        ttk.Entry(dev_row2, textvariable=self.var_machine_id, width=25).pack(side=tk.LEFT, padx=5)
        ttk.Label(dev_row2, text="Device Serial:", width=15).pack(side=tk.LEFT, padx=(20, 0))
        ttk.Entry(dev_row2, textvariable=self.var_device_serial, width=25).pack(side=tk.LEFT, padx=5)
        
        # Row 3: Software, Hardware, Firmware versions
        dev_row3 = ttk.Frame(device_frame)
        dev_row3.pack(fill=tk.X, pady=2)
        ttk.Label(dev_row3, text="Software Ver:", width=15).pack(side=tk.LEFT)
        ttk.Entry(dev_row3, textvariable=self.var_sw_version, width=12).pack(side=tk.LEFT, padx=5)
        ttk.Label(dev_row3, text="Hardware Ver:", width=12).pack(side=tk.LEFT, padx=(10, 0))
        ttk.Entry(dev_row3, textvariable=self.var_hw_version, width=12).pack(side=tk.LEFT, padx=5)
        ttk.Label(dev_row3, text="Firmware Ver:", width=12).pack(side=tk.LEFT, padx=(10, 0))
        ttk.Entry(dev_row3, textvariable=self.var_fw_version, width=12).pack(side=tk.LEFT, padx=5)
        
        # Preview section
        preview_frame = ttk.LabelFrame(parent, text="DICOM Information", padding=10)
        preview_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        self.info_text = scrolledtext.ScrolledText(preview_frame, height=15, wrap=tk.WORD)
        self.info_text.pack(fill=tk.BOTH, expand=True)
        
        # Buttons
        button_frame = ttk.Frame(parent)
        button_frame.pack(fill=tk.X, pady=10)
        
        self.convert_btn = ttk.Button(button_frame, text="Convert to MAIA 2", 
                                      command=self._convert, state=tk.DISABLED)
        self.convert_btn.pack(side=tk.LEFT, padx=5)
        
        self.view_output_btn = ttk.Button(button_frame, text="Open Output Folder", 
                                          command=self._open_output_folder, state=tk.DISABLED)
        self.view_output_btn.pack(side=tk.LEFT, padx=5)
        
        # Status
        self.status_label = ttk.Label(parent, text="Ready", relief=tk.SUNKEN, anchor=tk.W)
        self.status_label.pack(fill=tk.X)
    
    def _build_settings_tab(self, parent):
        """Build the settings tab content"""
        
        # Title
        title_label = ttk.Label(parent, text="Settings & Information", 
                               font=self.scaled_title_font)
        title_label.pack(pady=(0, 20))
        
        # Font Size Control
        font_frame = ttk.LabelFrame(parent, text="Appearance", padding=10)
        font_frame.pack(fill=tk.X, pady=(0, 20))
        
        font_control_row = ttk.Frame(font_frame)
        font_control_row.pack(fill=tk.X, pady=5)
        ttk.Label(font_control_row, text="Font Size:").pack(side=tk.LEFT, padx=(0, 10))
        font_spinbox = ttk.Spinbox(font_control_row, from_=8, to=32, textvariable=self.var_font_size, 
                                    width=8, command=self._update_font_size)
        font_spinbox.pack(side=tk.LEFT)
        font_spinbox.bind('<Return>', lambda e: self._update_font_size())
        ttk.Label(font_control_row, text="pt (8-32)").pack(side=tk.LEFT, padx=(5, 0))
        
        # Information Section
        info_frame = ttk.LabelFrame(parent, text="About This Utility", padding=10)
        info_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        
        info_text = scrolledtext.ScrolledText(info_frame, wrap=tk.WORD, height=20)
        info_text.pack(fill=tk.BOTH, expand=True)
        
        # Add helpful information
        info_content = """MAIA 3 to MAIA 2 Converter & Projection Viewer

PURPOSE:
This useful utility provides comprehensive tools for working with MAIA (Macular Integrity Assessment) Microperimetry data from both MAIA 2 and MAIA 3 devices.

CONVERTER TAB:
• Convert MAIA 3 DICOM's JSON Cartesian projection file to MAIA 2 XML Polar coordinate format
• Preview relevant MAIA 3 DICOM information including patient data, test results, and reliability metrics
• Edit patient information (PHI) and device information before export for de-identification or correction
• Converted and exported files: projection.xml, activeFixationTargets.xml, IR image, and color fundus image

PROJECTION VIEWER TAB:
• Visualize MAIA perimetry data overlaid on Infrared en face images
• Support for both MAIA 2 (XML) and MAIA 3 (DICOM) formats
• Display options:
  - Show/hide projection dots (test points)
  - Show/hide sensitivity values
  - Show/hide stim layer with adjustable transparency
  - Show/hide blind spot (optic nerve) marker
  - Show/hide MAIA 2 bounding box (1024x1024)
  - Ignore PRL (Preferred Retinal Locus) offset
• Export clean PNG images without axes or legends for publications
• Auto-rendering: visualization updates automatically when options change

KEY FEATURES:
• Adjustable font size (8-32pt) for accessibility
• Auto-preview of DICOM files upon selection
• Clean export suitable for clinical/research reports
• Comprehensive reliability metrics (fixation losses, false positives/negatives, BCEA)
• Fixation stability analysis with BCEA percentages

WORKFLOW:
1. Converter: Load MAIA 3 DICOM → Preview → Edit PHI/Device info (optional) → Convert
2. Viewer: Load MAIA 2 folder containing all raw files or MAIA 3 DICOM → Adjust display options → Export PNG

TECHNICAL NOTES:
• MAIA 3 DICOM files are automatically converted to temporary MAIA 2 format for viewing
• All conversions preserve original data integrity
• Exported images match native resolution (1024x1024 or 1536x1536)
• PHI editing only affects exported files, not source DICOM

VERSION: 2.0

Created by Li Fan, 2025"""
        
        info_text.insert('1.0', info_content)
        info_text.config(state=tk.DISABLED)  # Make read-only
        
        # Credits
        credits_frame = ttk.Frame(parent)
        credits_frame.pack(fill=tk.X)
        credits_label = ttk.Label(credits_frame, text="Created by Li Fan", 
                                 font=('Segoe UI', 12, 'italic'))
        credits_label.pack(pady=10)
    
    def _build_viewer_tab(self, parent):
        """Build the viewer tab content"""
        if VIEWER_AVAILABLE:
            # Embed the viewer
            self.viewer = MaiaGUI(parent, standalone=False)
        # The MaiaGUI will build its own widgets inside the parent frame
        
    def _browse_dicom(self):
        """Browse for DICOM file"""
        filename = filedialog.askopenfilename(
            title="Select MAIA 3 DICOM File",
            filetypes=[
                ("DICOM files", "*.dcm"),
                ("All files", "*.*")
            ]
        )
        if filename:
            self.var_dicom_path.set(filename)
            self._update_status("DICOM file selected")
            # Automatically preview the DICOM file
            self._preview_dicom()
    
    def _browse_output(self):
        """Browse for output directory"""
        dirname = filedialog.askdirectory(title="Select Output Directory")
        if dirname:
            self.var_output_dir.set(dirname)
    
    def _preview_dicom(self):
        """Preview DICOM file information"""
        dicom_path = self.var_dicom_path.get()
        if not dicom_path or not os.path.exists(dicom_path):
            messagebox.showerror("Error", "Please select a valid DICOM file")
            return
        
        self._update_status("Reading DICOM file...")
        
        # Run in thread to avoid blocking UI
        thread = threading.Thread(target=self._preview_dicom_thread, args=(dicom_path,))
        thread.daemon = True
        thread.start()
    
    def _preview_dicom_thread(self, dicom_path: str):
        """Thread function to preview DICOM"""
        try:
            reader = MAIA3DICOMReader(dicom_path)
            data = reader.read_perimetry_data()
            
            # Store data for later use in conversion
            self.dicom_data = data
            
            # Populate PHI fields with original DICOM data
            # Split patient name into first and last
            patient_name = data.patient.name or ""
            name_parts = patient_name.split("^") if "^" in patient_name else patient_name.split()
            first_name = name_parts[1] if len(name_parts) > 1 else ""
            last_name = name_parts[0] if len(name_parts) > 0 else ""
            
            self.root.after(0, self._populate_phi_fields, 
                          first_name, last_name, 
                          data.patient.patient_id or "",
                          data.patient.birth_date or "",
                          data.patient.sex or "")
            
            # Extract device information from DICOM
            ds = reader.ds
            manufacturer = ds.get("Manufacturer", "CenterVue")
            model_name = ds.get("ManufacturerModelName", "MAIA")
            device_serial = ds.get("DeviceSerialNumber", "")
            software_ver = ds.get("SoftwareVersions", "3.0.0")
            
            # Try to extract hardware/firmware from device info
            # These may not be standard DICOM tags, use defaults
            hardware_ver = "3"
            firmware_ver = "1.0"
            
            # Machine ID - try to construct from serial or use default
            machine_id = device_serial if device_serial else "MAIA3"
            
            self.root.after(0, self._populate_device_fields,
                          manufacturer, model_name, machine_id,
                          device_serial, software_ver,
                          hardware_ver, firmware_ver)
            
            # Format information
            info_lines = []
            info_lines.append("=" * 60)
            info_lines.append("MAIA 3 DICOM FILE INFORMATION")
            info_lines.append("=" * 60)
            info_lines.append("")
            
            info_lines.append("PATIENT INFORMATION:")
            info_lines.append(f"  Name: {data.patient.name}")
            info_lines.append(f"  ID: {data.patient.patient_id}")
            info_lines.append(f"  Birth Date: {data.patient.birth_date or 'N/A'}")
            info_lines.append(f"  Sex: {data.patient.sex or 'N/A'}")
            info_lines.append(f"  Age: {data.patient.age or 'N/A'}")
            info_lines.append("")
            
            info_lines.append("EXAM INFORMATION:")
            info_lines.append(f"  Study Date: {data.study_date}")
            info_lines.append(f"  Study Time: {data.study_time}")
            info_lines.append(f"  Laterality: {'Left' if data.laterality == 'L' else 'Right'} Eye")
            info_lines.append(f"  Test Duration: {data.test_duration:.1f} seconds")
            info_lines.append("")
            
            info_lines.append("FIELD OF VIEW:")
            info_lines.append(f"  Horizontal: {data.field_horizontal_extent:.2f}°")
            info_lines.append(f"  Vertical: {data.field_vertical_extent:.2f}°")
            info_lines.append("")
            
            info_lines.append("TEST PARAMETERS:")
            info_lines.append(f"  Background Luminance: {data.background_luminance:.2f} cd/m²")
            info_lines.append(f"  Max Stimulus Luminance: {data.max_stimulus_luminance:.2f} cd/m²")
            info_lines.append(f"  Stimulus Area: {data.stimulus_area:.2f} deg²")
            info_lines.append(f"  Stimulus Duration: {data.stimulus_presentation_time:.0f} ms")
            info_lines.append("")
            
            info_lines.append("TEST POINTS:")
            info_lines.append(f"  Total Points: {len(data.test_points)}")
            if data.test_points:
                seen_count = sum(1 for p in data.test_points if p.sensitivity >= 0)
                not_seen_count = sum(1 for p in data.test_points if p.sensitivity == -1)
                info_lines.append(f"  Seen: {seen_count}")
                info_lines.append(f"  Not Seen: {not_seen_count}")
                
                # Calculate average sensitivity
                valid_sens = [p.sensitivity for p in data.test_points if p.sensitivity >= 0]
                if valid_sens:
                    avg_sens = sum(valid_sens) / len(valid_sens)
                    info_lines.append(f"  Average Sensitivity: {avg_sens:.2f} dB")
            info_lines.append("")
            
            info_lines.append("FOVEAL SENSITIVITY:")
            if data.foveal_sensitivity_measured:
                info_lines.append(f"  Measured: Yes")
                info_lines.append(f"  Value: {data.foveal_sensitivity:.2f} dB")
            else:
                info_lines.append(f"  Measured: No")
            info_lines.append("")
            
            info_lines.append("RELIABILITY:")
            if data.fixation_losses is not None:
                info_lines.append(f"  Fixation Losses: {data.fixation_losses:.1f}%")
            if data.false_positives is not None:
                info_lines.append(f"  False Positives (FP): {data.false_positives:.1f}%")
            if data.false_negatives is not None:
                info_lines.append(f"  False Negatives (FN): {data.false_negatives:.1f}%")
            
            # Add P1/P2 percentages from item_data if available
            if data.item_data and "item" in data.item_data:
                results = data.item_data["item"].get("results", {})
                if results:
                    fp_data = results.get("fp", {})
                    fn_data = results.get("fn", {})
                    
                    if fp_data and "percentage" in fp_data:
                        p1_percent = fp_data.get("percentage", 0)
                        info_lines.append(f"  P1 (False Positives): {p1_percent:.1f}%")
                    
                    if fn_data and "percentage" in fn_data:
                        p2_percent = fn_data.get("percentage", 0)
                        info_lines.append(f"  P2 (False Negatives): {p2_percent:.1f}%")
            
            info_lines.append("")
            
            # Add BCEA information
            info_lines.append("FIXATION STABILITY (BCEA):")
            if data.item_data and "item" in data.item_data:
                results = data.item_data["item"].get("results", {})
                if results and "analysis_results" in results:
                    analysis_res = results["analysis_results"]
                    
                    # BCEA 63.2%
                    if "bcea_632" in analysis_res and analysis_res["bcea_632"]:
                        bcea = analysis_res["bcea_632"]
                        area_deg2 = bcea.get("area_deg2", 0)
                        info_lines.append(f"  BCEA 63.2%: {area_deg2:.2f} deg²")
                    
                    # BCEA 95.0%
                    if "bcea_950" in analysis_res and analysis_res["bcea_950"]:
                        bcea = analysis_res["bcea_950"]
                        area_deg2 = bcea.get("area_deg2", 0)
                        info_lines.append(f"  BCEA 95.0%: {area_deg2:.2f} deg²")
                    
                    # Fixation center of mass stability indices
                    if "fixation_center_of_mass" in analysis_res:
                        cm = analysis_res["fixation_center_of_mass"]
                        stability = cm.get("stability", {})
                        if stability:
                            first = stability.get("first", 0)
                            second = stability.get("second", 0)
                            final = stability.get("final", 0)
                            if first > 0 or second > 0 or final > 0:
                                info_lines.append(f"  Stability Index 1: {first:.2f}%")
                                info_lines.append(f"  Stability Index 2: {second:.2f}%")
                                info_lines.append(f"  Stability Index Final: {final:.2f}%")
            
            if len([line for line in info_lines if line.startswith("  BCEA") or line.startswith("  Stability")]) == 0:
                info_lines.append("  Not Available")
            
            info_lines.append("")
            
            info_lines.append("IMAGES:")
            info_lines.append(f"  IR Image: {'Available' if data.registered_ir_image is not None else 'Not Available'}")
            info_lines.append(f"  Color Image: {'Available' if data.registered_color_image is not None else 'Not Available'}")
            info_lines.append("")
            
            if data.pupil_size_mm is not None:
                info_lines.append(f"PUPIL SIZE: {data.pupil_size_mm:.2f} mm")
                info_lines.append("")
            
            info_lines.append("DEVICE INFORMATION:")
            info_lines.append(f"  Manufacturer: {ds.get('Manufacturer', 'N/A')}")
            info_lines.append(f"  Model Name: {ds.get('ManufacturerModelName', 'N/A')}")
            info_lines.append(f"  Device Serial: {ds.get('DeviceSerialNumber', 'N/A')}")
            info_lines.append(f"  Software Version: {ds.get('SoftwareVersions', 'N/A')}")
            info_lines.append("")
            
            info_lines.append("PRIVATE DATA:")
            info_lines.append(f"  Item Data: {'Available' if data.item_data else 'Not Available'}")
            info_lines.append(f"  PRL Data: {'Available' if data.prl_data else 'Not Available'}")
            info_lines.append(f"  Fixation Data: {'Available' if data.fixation_data else 'Not Available'}")
            info_lines.append("")
            
            info_lines.append("=" * 60)
            info_lines.append("Ready to convert to MAIA 2 format")
            info_lines.append("=" * 60)
            
            info_text = "\n".join(info_lines)
            
            # Update UI in main thread
            self.root.after(0, self._update_preview_ui, info_text, True)
            
        except Exception as e:
            error_msg = f"Error reading DICOM file:\n{str(e)}"
            self.root.after(0, self._update_preview_ui, error_msg, False)
    
    def _populate_phi_fields(self, first_name: str, last_name: str, patient_id: str, dob: str, gender: str):
        """Populate PHI editing fields (called from main thread)"""
        self.var_first_name.set(first_name)
        self.var_last_name.set(last_name)
        self.var_patient_id.set(patient_id)
        self.var_dob.set(dob)
        self.var_gender.set(gender)
    
    def _populate_device_fields(self, manufacturer: str, model_name: str, machine_id: str,
                                device_serial: str, software_ver: str, hardware_ver: str, firmware_ver: str):
        """Populate device information fields (called from main thread)"""
        self.var_manufacturer.set(manufacturer)
        self.var_model_name.set(model_name)
        self.var_machine_id.set(machine_id)
        self.var_device_serial.set(device_serial)
        self.var_sw_version.set(software_ver)
        self.var_hw_version.set(hardware_ver)
        self.var_fw_version.set(firmware_ver)
    
    def _update_preview_ui(self, text: str, success: bool):
        """Update preview UI (called from main thread)"""
        self.info_text.delete(1.0, tk.END)
        self.info_text.insert(1.0, text)
        
        if success:
            self.convert_btn.config(state=tk.NORMAL)
            self._update_status("DICOM preview loaded - ready to convert")
        else:
            self.convert_btn.config(state=tk.DISABLED)
            self._update_status("Error reading DICOM file")
    
    def _convert(self):
        """Convert DICOM to MAIA 2 format"""
        dicom_path = self.var_dicom_path.get()
        output_dir = self.var_output_dir.get()
        
        if not dicom_path or not os.path.exists(dicom_path):
            messagebox.showerror("Error", "Please select a valid DICOM file")
            return
        
        if not output_dir:
            messagebox.showerror("Error", "Please select an output directory")
            return
        
        # Confirm conversion
        if not messagebox.askyesno("Confirm Conversion", 
                                   f"Convert DICOM to MAIA 2 format?\n\nOutput: {output_dir}"):
            return
        
        self._update_status("Converting...")
        self.convert_btn.config(state=tk.DISABLED)
        
        # Run in thread
        thread = threading.Thread(target=self._convert_thread, 
                                 args=(dicom_path, output_dir))
        thread.daemon = True
        thread.start()
    
    def _convert_thread(self, dicom_path: str, output_dir: str):
        """Thread function to perform conversion"""
        try:
            # Use stored DICOM data if available, otherwise read fresh
            if self.dicom_data is not None:
                data = self.dicom_data
            else:
                reader = MAIA3DICOMReader(dicom_path)
                data = reader.read_perimetry_data()
            
            # Apply PHI edits if any fields have been modified
            first_name = self.var_first_name.get().strip()
            last_name = self.var_last_name.get().strip()
            patient_id = self.var_patient_id.get().strip()
            dob = self.var_dob.get().strip()
            gender = self.var_gender.get().strip()
            
            # Update patient data with edited values
            if first_name or last_name:
                # Reconstruct name in DICOM format (Last^First)
                data.patient.name = f"{last_name}^{first_name}" if last_name and first_name else (last_name or first_name)
            if patient_id:
                data.patient.patient_id = patient_id
            if dob:
                data.patient.birth_date = dob
            if gender:
                data.patient.sex = gender
            
            # Create exporter
            exporter = MAIA2Exporter(data)
            
            # Export all files
            results = exporter.export_all(
                output_dir
            )
            
            # Update settings in projection.xml if needed
            # (Re-export with custom settings)
            projection_path = os.path.join(output_dir, "projection.xml")
            exporter.export_projection_xml(
                projection_path,
                machine_id=self.var_machine_id.get(),
                software_version=self.var_sw_version.get(),
                hardware_version=self.var_hw_version.get(),
                firmware_version=self.var_fw_version.get()
            )
            
            # Format results
            result_lines = []
            result_lines.append("Conversion Results:")
            result_lines.append("")
            for filename, success in results.items():
                status = "✓ Success" if success else "✗ Failed"
                result_lines.append(f"  {filename}: {status}")
            result_lines.append("")
            result_lines.append(f"Output directory: {output_dir}")
            
            result_text = "\n".join(result_lines)
            
            # Update UI
            self.root.after(0, self._conversion_complete, result_text, True)
            
        except Exception as e:
            error_msg = f"Conversion failed:\n{str(e)}"
            self.root.after(0, self._conversion_complete, error_msg, False)
    
    def _conversion_complete(self, message: str, success: bool):
        """Handle conversion completion (called from main thread)"""
        self.convert_btn.config(state=tk.NORMAL)
        
        if success:
            self.view_output_btn.config(state=tk.NORMAL)
            self._update_status("Conversion completed successfully")
            messagebox.showinfo("Success", message)
        else:
            self._update_status("Conversion failed")
            messagebox.showerror("Error", message)
    
    def _open_output_folder(self):
        """Open output folder in file explorer"""
        output_dir = self.var_output_dir.get()
        if os.path.exists(output_dir):
            if sys.platform == 'win32':
                os.startfile(output_dir)
            elif sys.platform == 'darwin':
                os.system(f'open "{output_dir}"')
            else:
                os.system(f'xdg-open "{output_dir}"')
    
    def _update_status(self, message: str):
        """Update status bar"""
        self.status_label.config(text=message)


def main():
    """Main entry point"""
    root = tk.Tk()
    app = MAIA3ConverterGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
