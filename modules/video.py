import math
import os
import shutil
import subprocess
from PIL import Image, ImageOps
from io import BytesIO

# Utility constant for color format parsing (used only by video logic)
_COLOR_FMT_CODE = {
    "r": 0, "R": 1, "g": 2, "G": 3, "b": 4, "B": 5, "w": 6, "W": 7, "x": 8
}

def _invert_byte(b):
    """Inverts a single byte value (0-255)."""
    return 255 - b

def _parse_color_format(color_format_string):
    """
    Parses a color format string (e.g., "bgrx") and returns its properties.
    This is a standalone utility function within the video module.
    """
    result = {"is_valid": True, "message": ""}

    color_format_string = color_format_string.strip()

    # Validate characters
    for c in color_format_string:
        if c.lower() not in _COLOR_FMT_CODE:
            result["is_valid"] = False
            result["message"] = f"Invalid color format character: {c}"
            return result

    red_count = color_format_string.lower().count('r')
    green_count = color_format_string.lower().count('g')
    blue_count = color_format_string.lower().count('b')
    white_count = color_format_string.lower().count('w')
    unused_count = color_format_string.lower().count('x')

    rgb_count = red_count + green_count + blue_count

    # Check for invalid combinations
    if white_count > 0 and rgb_count > 0:
        result["is_valid"] = False
        result["message"] = "Cannot mix grayscale (w) with RGB (r, g, b) channels"
        return result

    if white_count == 0 and rgb_count == 0:
        result["is_valid"] = False
        result["message"] = "Must specify at least one color channel"
        return result

    # Build color format list
    color_format_list = list(color_format_string) # Convert string to list of characters

    result["used_color_bytes"] = rgb_count + white_count
    result["unused_color_bytes"] = unused_count
    result["color_bytes"] = result["used_color_bytes"] + result["unused_color_bytes"]
    result["color_mode"] = 0 if white_count > 0 else 1  # GRAYSCALE or RGB
    result["color_format"] = color_format_list

    return result

def _set_color_format(bw_instance, color_format_string):
    """
    Sets the color format for the BinaryWaterfall instance's visualization.
    Updates related attributes like used_color_bytes, color_bytes, color_format.
    """
    parsed = _parse_color_format(color_format_string)

    if not parsed["is_valid"]:
        raise ValueError(parsed["message"])

    bw_instance.used_color_bytes = parsed["used_color_bytes"]
    bw_instance.unused_color_bytes = parsed["unused_color_bytes"]
    bw_instance.color_bytes = parsed["color_bytes"]
    bw_instance.color_format = parsed["color_format"]

def _get_address(bw_instance, ms):
    """Calculates the file address corresponding to a given time (ms) based on current settings."""
    # This logic depends on width, color_bytes, total_bytes, audio_length_ms, and alignment
    address_block_size = bw_instance.width * bw_instance.color_bytes
    total_blocks = math.ceil(bw_instance.total_bytes / address_block_size)
    
    # Handle case where audio_length_ms might be 0 or None if file is empty/not computed
    if bw_instance.audio_length_ms is None or bw_instance.audio_length_ms == 0:
        # Fallback to simple byte position if audio duration is not available or 0
        if bw_instance.total_bytes == 0:
            return 0
        # If no audio duration, map ms directly to a byte-based progress
        # This is a simplification; a more robust solution might require a "time_per_byte" calculation
        # For now, let's assume we need audio_length_ms to be meaningful for full address calculation
        if bw_instance.total_bytes > 0:
            # If audio_length_ms is 0, this will cause division by zero.
            # Returning 0 as a default for address in this edge case.
            # A more robust solution might involve a different way to map time for zero-duration files.
            pass

    # Ensure audio_length_ms is not zero to prevent division by zero
    if bw_instance.audio_length_ms == 0: # Should be handled by initial check, but good to be safe
        address_block_index = 0
    else:
        address_block_index = round(total_blocks * (ms / bw_instance.audio_length_ms))
    
    if bw_instance.alignment == 0:  # START
        address_block_index -= bw_instance.height
    elif bw_instance.alignment == 2:  # MIDDLE
        address_block_index -= round(bw_instance.height / 2)

    address = address_block_index * address_block_size
    return address

def _get_playhead_row(bw_instance):
    """Determines the row index for the playhead based on alignment."""
    if bw_instance.alignment == 1:  # END
        return 0
    elif bw_instance.alignment == 0:  # START
        return bw_instance.height - 1
    else:  # MIDDLE
        return round((bw_instance.height - 1) / 2)

def _get_frame_bytestring(bw_instance, ms):
    """Generates the raw RGB bytestring for a single frame at a given time (ms)."""
    picture_bytes_buffer = BytesIO()
    address = _get_address(bw_instance, ms)

    # Compensate for negative addresses (start before file beginning)
    if address < 0:
        # Pad with black pixels for the "negative" part
        picture_bytes_buffer.write(b"\x00" * 3 * round(-address / bw_instance.color_bytes))
        address = 0

    frame_bytes = bw_instance.get_file_bytes( # Uses BinaryWaterfall's file access
        address=address,
        count=(bw_instance.width * bw_instance.height * bw_instance.color_bytes)
    )

    full_length_rgb = (bw_instance.width * bw_instance.height * 3)

    idx = 0 # Index for reading from frame_bytes
    for row in range(bw_instance.height):
        for col in range(bw_instance.width):
            if picture_bytes_buffer.tell() >= full_length_rgb:
                break # Stop if we have enough RGB bytes for the full image

            this_byte_rgb = [b'\x00', b'\x00', b'\x00'] # Initialize RGB components

            # Process each channel specified in the color_format
            for c in bw_instance.color_format:
                c_lower = c.lower()

                current_byte_value = frame_bytes[idx] if idx < len(frame_bytes) else 0

                if c_lower == 'r':  # Red
                    this_byte_rgb[0] = bytes([current_byte_value])
                elif c_lower == 'R':  # Red inverted
                    this_byte_rgb[0] = bytes([_invert_byte(current_byte_value)])
                elif c_lower == 'g':  # Green
                    this_byte_rgb[1] = bytes([current_byte_value])
                elif c_lower == 'G':  # Green inverted
                    this_byte_rgb[1] = bytes([_invert_byte(current_byte_value)])
                elif c_lower == 'b':  # Blue
                    this_byte_rgb[2] = bytes([current_byte_value])
                elif c_lower == 'B':  # Blue inverted
                    this_byte_rgb[2] = bytes([_invert_byte(current_byte_value)])
                elif c_lower == 'w':  # White (RGB)
                    this_byte_rgb[0] = bytes([current_byte_value])
                    this_byte_rgb[1] = bytes([current_byte_value])
                    this_byte_rgb[2] = bytes([current_byte_value])
                elif c_lower == 'W':  # White inverted
                    inv = _invert_byte(current_byte_value)
                    this_byte_rgb[0] = bytes([inv])
                    this_byte_rgb[1] = bytes([inv])
                    this_byte_rgb[2] = bytes([inv])
                # 'x' is unused - skip incrementing idx

                if c_lower != 'x':
                    idx += 1
            
            # Write the R, G, B bytes for the current pixel
            picture_bytes_buffer.write(this_byte_rgb[0])
            picture_bytes_buffer.write(this_byte_rgb[1])
            picture_bytes_buffer.write(this_byte_rgb[2])
        else:
            continue # Continue to next row
        break # Break from outer loop if inner loop broke

    # Pad if needed (if file ended prematurely or address was too large)
    picture_bytes_length = picture_bytes_buffer.tell()
    if picture_bytes_length < full_length_rgb:
        pad_length = full_length_rgb - picture_bytes_length
        picture_bytes_buffer.write(b"\x00" * pad_length)

    # Apply playhead effect
    if bw_instance.playhead_visible:
        playhead_row = _get_playhead_row(bw_instance)
        row_size = bw_instance.width * 3 # 3 bytes per pixel (R,G,B)
        playhead_start = playhead_row * row_size
        playhead_end = playhead_start + row_size

        current_bytes = picture_bytes_buffer.getvalue() # Get all bytes generated so far
        if playhead_end <= len(current_bytes):
            playhead_segment = bytearray(current_bytes[playhead_start:playhead_end])
            # Invert and brighten the playhead row for visibility
            for i in range(len(playhead_segment)):
                playhead_segment[i] = min(255, playhead_segment[i] + 80) # Brighten
            
            # Reconstruct the image bytes with the modified playhead row
            picture_bytes_buffer = BytesIO()
            picture_bytes_buffer.write(current_bytes[:playhead_start])
            picture_bytes_buffer.write(bytes(playhead_segment))
            picture_bytes_buffer.write(current_bytes[playhead_end:])

    return picture_bytes_buffer.getvalue()

def _get_frame_image(bw_instance, ms):
    """Generates a PIL Image object for a frame at a given time (ms)."""
    frame_bytestring = _get_frame_bytestring(bw_instance, ms)
    img = Image.frombytes("RGB", (bw_instance.width, bw_instance.height), frame_bytestring)

    # Apply flips
    if bw_instance.flip_v:
        img = ImageOps.flip(img)
    if bw_instance.flip_h:
        img = ImageOps.mirror(img)

    return img

def _set_dims(bw_instance, width, height):
    """Sets the visualization dimensions for the BinaryWaterfall instance."""
    if width < 4:
        raise ValueError("Visualization width must be at least 4")
    if height < 4:
        raise ValueError("Visualization height must be at least 4")
    bw_instance.width = width
    bw_instance.height = height
    bw_instance.dim = (bw_instance.width, bw_instance.height)

def _set_flip(bw_instance, flip_v, flip_h):
    """Sets the vertical and horizontal flip options for the BinaryWaterfall instance."""
    bw_instance.flip_v = flip_v
    bw_instance.flip_h = flip_h

def _set_alignment(bw_instance, alignment):
    """Sets the vertical alignment of the visualization (0=Start, 1=End, 2=Middle)."""
    bw_instance.alignment = alignment

def _set_playhead_visible(bw_instance, playhead_visible):
    """Sets the visibility of the playhead for the BinaryWaterfall instance."""
    bw_instance.playhead_visible = playhead_visible

def _cleanup_video(bw_instance):
    """Deletes the temporary video file associated with the BinaryWaterfall instance."""
    if bw_instance.video_filename is None:
        return
    try:
        os.remove(bw_instance.video_filename)
        # Also clean up the directory where frames were stored
        frame_dir = os.path.join(bw_instance.temp_dir, "frames")
        if os.path.exists(frame_dir):
            shutil.rmtree(frame_dir)
    except FileNotFoundError:
        pass
    bw_instance.video_filename = None # Ensure it's reset

def _generate_video(bw_instance, video_fps, output_video_path, progress_callback=None):
    """
    Generates a video file from the binary data.
    Requires FFmpeg to be installed and accessible in the system's PATH.
    """
    if bw_instance.filename is None or bw_instance.total_bytes == 0:
        raise ValueError("Cannot generate video: No file loaded or file is empty.")
    if bw_instance.audio_length_ms is None or bw_instance.audio_length_ms == 0:
        raise ValueError("Cannot generate video: Audio duration not available or is zero. Ensure audio is computed.")
    if video_fps <= 0:
        raise ValueError("Video FPS must be greater than 0.")

    _cleanup_video(bw_instance) # Clean up previous video and frames

    frame_temp_dir = os.path.join(bw_instance.temp_dir, "frames")
    os.makedirs(frame_temp_dir, exist_ok=True)

    total_duration_seconds = bw_instance.audio_length_ms / 1000.0
    num_frames = math.ceil(total_duration_seconds * video_fps)
    ms_per_frame = (bw_instance.audio_length_ms / num_frames) if num_frames > 0 else 0

    frame_paths = []

    for i in range(num_frames):
        current_ms = round(i * ms_per_frame)
        frame_img = _get_frame_image(bw_instance, current_ms)
        frame_path = os.path.join(frame_temp_dir, f"frame_{i:05d}.png") # e.g., frame_00000.png
        frame_img.save(frame_path)
        frame_paths.append(frame_path)
        if progress_callback:
            progress_callback(i + 1, num_frames, "Generating frames")

    if not frame_paths:
        raise RuntimeError("No frames were generated.")

    # FFmpeg command to stitch frames into a video
    # -y overwrites output file without asking
    # -framerate sets input frame rate
    # -i specifies input pattern (frame_%05d.png)
    # -c:v libx264 specifies H.264 video codec
    # -pix_fmt yuv420p for broad compatibility (especially with QuickTime)
    # -r sets output frame rate (important if input framerate doesn't match desired output)
    ffmpeg_command = [
        "ffmpeg",
        "-y",
        "-framerate", str(video_fps),
        "-i", os.path.join(frame_temp_dir, "frame_%05d.png"),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-r", str(video_fps),
        output_video_path
    ]

    if progress_callback:
        progress_callback(0, 1, "Stitching video with FFmpeg")

    try:
        subprocess.run(ffmpeg_command, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        raise RuntimeError(
            f"FFmpeg video generation failed: {e.stderr}"
            f"\nCommand: {' '.join(ffmpeg_command)}"
            f"\nStdout: {e.stdout}"
        )
    except FileNotFoundError:
        raise RuntimeError("FFmpeg not found. Please ensure FFmpeg is installed and in your system's PATH.")

    bw_instance.video_filename = output_video_path
    if progress_callback:
        progress_callback(1, 1, "Video generated successfully")