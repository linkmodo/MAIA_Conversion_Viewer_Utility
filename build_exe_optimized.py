"""
Optimized build script for MAIA Converter GUI
Creates a smaller executable by excluding unnecessary packages
"""
import subprocess
import sys
import os
import shutil

def check_dependencies():
    """Check if all required dependencies are installed"""
    print("Checking dependencies...")
    
    required = {
        'PyInstaller': 'pyinstaller',
        'pydicom': 'pydicom',
        'PIL': 'pillow',
        'numpy': 'numpy',
        'matplotlib': 'matplotlib',
        'cv2': 'opencv-python'
    }
    
    missing = []
    for module, package in required.items():
        try:
            __import__(module)
            print(f"  ✓ {package}")
        except ImportError:
            print(f"  ✗ {package} (missing)")
            missing.append(package)
    
    if missing:
        print(f"\nInstalling missing packages: {', '.join(missing)}")
        subprocess.check_call([sys.executable, "-m", "pip", "install"] + missing)
        print("✓ All dependencies installed")
    
    return True

def clean_build_artifacts():
    """Clean old build artifacts"""
    print("\nCleaning old build artifacts...")
    artifacts = ['build', 'dist', '__pycache__', 'MAIA_Converter.spec', 'MAIA_Converter_optimized.spec']
    
    for artifact in artifacts:
        if os.path.exists(artifact):
            try:
                if os.path.isdir(artifact):
                    shutil.rmtree(artifact)
                else:
                    os.remove(artifact)
                print(f"  ✓ Removed {artifact}")
            except Exception as e:
                print(f"  ⚠ Could not remove {artifact}: {e}")

def build_executable():
    """Build the executable using PyInstaller with optimizations"""
    print("\n" + "="*60)
    print("Building MAIA Converter GUI - OPTIMIZED BUILD")
    print("Excluding unnecessary packages to reduce size")
    print("="*60 + "\n")
    
    # Clean old artifacts
    clean_build_artifacts()
    
    # Check dependencies
    if not check_dependencies():
        print("Failed to install dependencies")
        return False
    
    # PyInstaller command with optimizations
    cmd = [
        sys.executable,
        "-m", "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name", "MAIA_Converter",
        "--optimize", "2",  # Optimize bytecode
        "--strip",          # Strip symbols
        "--noupx",          # Disable UPX (can cause antivirus issues)
        
        # Exclude large unnecessary packages
        "--exclude-module", "pandas",
        "--exclude-module", "scipy",
        "--exclude-module", "sklearn",
        "--exclude-module", "tensorflow",
        "--exclude-module", "torch",
        "--exclude-module", "pytest",
        "--exclude-module", "IPython",
        "--exclude-module", "jupyter",
        "--exclude-module", "notebook",
        "--exclude-module", "sphinx",
        "--exclude-module", "pip",
        "--exclude-module", "wheel",
        "--exclude-module", "test",
        "--exclude-module", "unittest",
        "--exclude-module", "pkg_resources",
        "--exclude-module", "setuptools",
        "--exclude-module", "distutils",
        
        # Add required data files
        "--add-data", "maia_projection_viewer.py;.",
        "--add-data", "maia3_dicom_reader.py;.",
        "--add-data", "maia2_exporter.py;.",
        
        # Hidden imports (only what we need)
        "--hidden-import", "PIL",
        "--hidden-import", "PIL.Image",
        "--hidden-import", "PIL.ImageTk",
        "--hidden-import", "pydicom",
        "--hidden-import", "matplotlib.backends.backend_tkagg",
        "--hidden-import", "numpy",
        "--hidden-import", "cv2",
        
        "maia3_converter_gui.py"
    ]
    
    print("Running PyInstaller with optimizations...")
    print(f"Excluding: pandas, scipy, sklearn, torch, pytest, and more...\n")
    
    try:
        subprocess.check_call(cmd)
        print("\n" + "="*60)
        print("✓ Build complete!")
        print("="*60)
        
        exe_path = os.path.abspath('dist/MAIA_Converter.exe')
        if os.path.exists(exe_path):
            size_mb = os.path.getsize(exe_path) / (1024 * 1024)
            print(f"\nExecutable: {exe_path}")
            print(f"Size: {size_mb:.1f} MB")
            
            if size_mb > 500:
                print("\n⚠ WARNING: Executable is still very large!")
                print("This may indicate unnecessary packages are being bundled.")
                print("Check your Python environment for large packages.")
            elif size_mb > 200:
                print("\n⚠ Size is larger than expected (should be ~100-150 MB)")
            else:
                print("\n✓ Size looks good!")
        
        print("\nYou can now distribute the .exe file.")
        print("No Python installation required on user machines!")
        return True
    except subprocess.CalledProcessError as e:
        print(f"\n✗ Build failed: {e}")
        return False

def analyze_environment():
    """Analyze Python environment for large packages"""
    print("\n" + "="*60)
    print("Analyzing Python Environment")
    print("="*60 + "\n")
    
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "list"],
            capture_output=True,
            text=True
        )
        
        print("Installed packages:")
        lines = result.stdout.split('\n')
        large_packages = ['pandas', 'scipy', 'sklearn', 'tensorflow', 'torch', 'pytest']
        
        found_large = []
        for line in lines:
            for pkg in large_packages:
                if pkg in line.lower():
                    found_large.append(line.strip())
                    print(f"  ⚠ {line.strip()}")
        
        if found_large:
            print(f"\n⚠ Found {len(found_large)} large packages that may bloat the .exe")
            print("Consider creating a clean virtual environment with only:")
            print("  pip install pydicom pillow numpy matplotlib opencv-python")
        else:
            print("\n✓ No large unnecessary packages found")
            
    except Exception as e:
        print(f"Could not analyze environment: {e}")

if __name__ == "__main__":
    try:
        # Analyze environment first
        analyze_environment()
        
        # Build
        success = build_executable()
        
        if not success:
            print("\nTroubleshooting:")
            print("1. Check that all dependencies are installed")
            print("2. Try building in a clean virtual environment")
            print("3. Remove large unused packages (pandas, scipy, etc.)")
        
    except KeyboardInterrupt:
        print("\n\nBuild cancelled by user.")
    except Exception as e:
        print(f"\n\nError during build: {e}")
        import traceback
        traceback.print_exc()
    finally:
        input("\nPress Enter to exit...")
        sys.exit(0 if success else 1)
