"""
Automated cleanup script for MAIA Converter project
Removes unnecessary files and keeps only essential components
"""
import os
import shutil
from pathlib import Path

def confirm_action(message):
    """Ask user for confirmation"""
    response = input(f"{message} (y/n): ").strip().lower()
    return response == 'y'

def safe_remove(path, item_type="file"):
    """Safely remove a file or directory"""
    try:
        if os.path.exists(path):
            if item_type == "dir":
                shutil.rmtree(path)
                print(f"  ✓ Removed directory: {path}")
            else:
                os.remove(path)
                print(f"  ✓ Removed file: {path}")
            return True
        else:
            print(f"  ⊘ Not found: {path}")
            return False
    except Exception as e:
        print(f"  ✗ Error removing {path}: {e}")
        return False

def cleanup_project():
    """Clean up unnecessary files from the project"""
    print("="*60)
    print("MAIA Converter Project Cleanup")
    print("="*60)
    print("\nThis will remove:")
    print("  - Build artifacts (__pycache__, build/, dist/)")
    print("  - Old/redundant documentation")
    print("  - Unused scripts")
    print("  - Empty folders")
    print("  - Old requirements.txt (replaced with requirements_minimal.txt)")
    print("\nEssential files will be kept:")
    print("  - Core .py files (gui, reader, exporter, viewer)")
    print("  - requirements_minimal.txt")
    print("  - Build scripts")
    print("  - Main documentation (README.md, etc.)")
    print()
    
    if not confirm_action("Proceed with cleanup?"):
        print("Cleanup cancelled.")
        return
    
    print("\n" + "="*60)
    print("Starting cleanup...")
    print("="*60)
    
    # Build artifacts
    print("\n[1/5] Removing build artifacts...")
    safe_remove("__pycache__", "dir")
    safe_remove("build", "dir")
    safe_remove(".venv", "dir")
    safe_remove("MAIA_Converter.spec")
    
    # Keep the .exe but remove dist folder
    if os.path.exists("dist/MAIA_Converter.exe"):
        if confirm_action("\nCopy MAIA_Converter.exe to current directory before removing dist/?"):
            try:
                shutil.copy("dist/MAIA_Converter.exe", "MAIA_Converter.exe")
                print("  ✓ Copied MAIA_Converter.exe")
            except Exception as e:
                print(f"  ✗ Error copying: {e}")
    safe_remove("dist", "dir")
    
    # Old documentation
    print("\n[2/5] Removing redundant documentation...")
    safe_remove("INTEGRATED_VIEWER_SUMMARY.md")
    safe_remove("MAIA2_BBOX_CROP_FEATURE.md")
    safe_remove("MAIA3_CONVERTER_README.md")
    safe_remove("PROJECT_SUMMARY.md")
    safe_remove("VIEWER_QUICK_REFERENCE.md")
    safe_remove("VIEWER_UPDATE_SUMMARY.md")
    safe_remove("Instructions.md")
    
    # Old scripts
    print("\n[3/5] Removing unused scripts...")
    safe_remove("maia3_converter_cli.py")
    safe_remove("test_converter.py")
    safe_remove("convert_maia3.bat")
    
    # Empty folders
    print("\n[4/5] Removing empty folders...")
    safe_remove("MAIA 3 RAW DATA", "dir")
    safe_remove("MAIA raw data", "dir")
    safe_remove("MAIA2_Export", "dir")
    
    # Update requirements
    print("\n[5/5] Updating requirements...")
    if os.path.exists("requirements.txt"):
        if confirm_action("Replace requirements.txt with requirements_minimal.txt?"):
            safe_remove("requirements.txt")
            if os.path.exists("requirements_minimal.txt"):
                shutil.copy("requirements_minimal.txt", "requirements.txt")
                print("  ✓ Created requirements.txt from requirements_minimal.txt")
    
    print("\n" + "="*60)
    print("Cleanup complete!")
    print("="*60)
    print("\nRemaining essential files:")
    
    essential_files = [
        "maia3_converter_gui.py",
        "maia3_dicom_reader.py",
        "maia2_exporter.py",
        "maia_projection_viewer.py",
        "requirements.txt",
        "build_exe.py",
        "build_exe.bat",
        "README.md",
        "BUILD_INSTRUCTIONS.md",
        "QUICKSTART.md"
    ]
    
    for file in essential_files:
        if os.path.exists(file):
            size = os.path.getsize(file)
            print(f"  ✓ {file} ({size:,} bytes)")
    
    if os.path.exists("MAIA_Converter.exe"):
        size = os.path.getsize("MAIA_Converter.exe")
        print(f"  ✓ MAIA_Converter.exe ({size:,} bytes)")
    
    print("\nProject is now clean and ready for distribution!")

if __name__ == "__main__":
    try:
        cleanup_project()
    except KeyboardInterrupt:
        print("\n\nCleanup cancelled by user.")
    except Exception as e:
        print(f"\n\nError during cleanup: {e}")
    finally:
        input("\nPress Enter to exit...")
