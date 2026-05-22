import os
import shutil
import tempfile
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

def copy_edge_profile(src_dir, profile_name, dest_dir):
    """
    Safely copies the essential parts of the active Edge profile to a temporary directory,
    skipping locked files, so that Playwright can launch it even if Edge is already open.
    """
    profile_src = os.path.join(src_dir, profile_name)
    profile_dest = os.path.join(dest_dir, profile_name)

    if not os.path.exists(profile_src):
        raise FileNotFoundError(f"Edge profile source directory not found: {profile_src}")

    logging.info(f"Copying Edge profile from '{profile_src}' to '{profile_dest}'...")
    
    # Create destination directory structure
    os.makedirs(profile_dest, exist_ok=True)
    
    # We will copy the profile folder but skip known locking files and handle errors gracefully
    ignored_patterns = {
        'lockfile', 'lock', 'LOCK', 'SingletonLock', 'SingletonCookie', 'SingletonSocket',
        'Cache', 'Code Cache', 'GPUCache', 'Service Worker/CacheStorage'
    }

    copied_count = 0
    skipped_count = 0

    for root, dirs, files in os.walk(profile_src):
        # Determine relative path to construct destination path
        rel_path = os.path.relpath(root, profile_src)
        
        # Skip directories that match ignored patterns
        skip_dir = False
        for pattern in ignored_patterns:
            if pattern in rel_path.split(os.sep):
                skip_dir = True
                break
        if skip_dir:
            continue
            
        dest_root = os.path.join(profile_dest, rel_path) if rel_path != "." else profile_dest
        os.makedirs(dest_root, exist_ok=True)

        for file in files:
            # Skip files matching ignored patterns
            if any(pattern.lower() in file.lower() for pattern in ignored_patterns):
                skipped_count += 1
                continue
                
            src_file = os.path.join(root, file)
            dest_file = os.path.join(dest_root, file)
            
            try:
                # Use copy2 to preserve metadata if possible
                shutil.copy2(src_file, dest_file)
                copied_count += 1
            except (PermissionError, shutil.SameFileError, FileNotFoundError, IOError) as e:
                # If file is locked (PermissionError) or otherwise inaccessible, skip it
                logging.debug(f"Skipping locked/inaccessible file: {src_file} - Error: {e}")
                skipped_count += 1

    # Also copy the Local State file from the root User Data folder (crucial for profile selection)
    local_state_src = os.path.join(src_dir, "Local State")
    local_state_dest = os.path.join(dest_dir, "Local State")
    if os.path.exists(local_state_src):
        try:
            shutil.copy2(local_state_src, local_state_dest)
            copied_count += 1
        except Exception as e:
            logging.warning(f"Could not copy Local State: {e}")

    logging.info(f"Profile copy complete. Copied: {copied_count} files. Skipped/Ignored: {skipped_count} files.")
    return dest_dir

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    
    src = os.getenv("EDGE_USER_DATA_DIR")
    profile = os.getenv("EDGE_PROFILE", "Default")
    
    # Test copying to a local temp folder
    temp_dir = os.path.join(os.path.dirname(__file__), ".edge_profile_temp")
    try:
        copy_edge_profile(src, profile, temp_dir)
        print("Success! Profile copied to .edge_profile_temp")
    except Exception as e:
        print(f"Error copying profile: {e}")
