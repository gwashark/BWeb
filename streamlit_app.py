import streamlit as st
import os
import tempfile
import shutil
import streamlit as st
import os
import tempfile
import shutil
import math # Still used for ceil in metric display
import subprocess # For calling FFmpeg
from PIL import Image # For thumbnail and Image.Resampling
from io import BytesIO

# Import the refactored functions from the lib directory
import modules.audio as audio
import modules.video as video

# ============== Core BinaryWaterfall Class ==============

class BinaryWaterfall:
    """
    Binary Waterfall abstraction class for converting binary files to audio and images.
    This class now delegates audio and video processing to functions in lib/audio.py
    and lib/video.py respectively, while maintaining core file handling and state.
    """

    def __init__(self,
                 filename=None,
                 width=48,
                 height=48,
                 color_format_string="bgrx",
                 num_channels=1,
                 sample_bytes=1,
                 sample_rate=32000,
                 volume=100,
                 flip_v=True,
                 flip_h=False,
                 alignment=2,  # MIDDLE
                 playhead_visible=True,
                 video_fps=25 # New parameter for video frame rate
                 ):
        # Audio related attributes
        self.audio_length_ms = None
        self.volume = volume
        self.sample_rate = sample_rate
        self.sample_bytes = sample_bytes
        self.num_channels = num_channels
        self.audio_filename = None # Path to the temporary WAV file

        # Video related attributes
        self.height = height
        self.width = width
        self.dim = (self.width, self.height) # For convenience (width, height tuple)
        self.color_format = None        # Parsed list of color channels (e.g., ['b', 'g', 'r', 'x'])
        self.color_bytes = None         # Total bytes per pixel (used + unused channels)
        self.unused_color_bytes = None  # Number of 'x' channels per pixel
        self.used_color_bytes = None    # Number of R, G, B, W channels per pixel
        self.flip_v = flip_v
        self.flip_h = flip_h
        self.alignment = alignment
        self.playhead_visible = playhead_visible
        self.video_fps = video_fps
        self.video_filename = None # Path to the temporary generated video file (e.g., .mp4)
        self.combined_media_filename = None # Path to the final combined video+audio file

        # Core file attributes
        self.filename = None            # Original input file path
        self.total_bytes = None         # Total size of the input file
        self.file = None                # Open file handle for the input file
        self.temp_dir = tempfile.mkdtemp() # Temporary directory for all generated files

        # Initialize file and settings
        self.set_filename(filename)
        self.set_color_format(color_format_string) # Delegates to lib.video

    def __del__(self):
        """Cleanup temporary files and close the main file on object destruction."""
        self.cleanup()

    def close_file(self):
        """Closes the main input file handle."""
        if self.file is not None:
            self.file.close()
            self.file = None
        self.filename = None

    def set_filename(self, filename):
        """
        Sets the main binary file to be processed.
        Releases previous file resources and initializes new ones.
        """
        # Clean up all associated generated media when a new file is loaded
        self.delete_audio()
        self.delete_video()
        self.delete_combined_media()

        if filename is None:
            self.close_file()
            self.total_bytes = None
            self.audio_filename = None
            self.video_filename = None
            self.combined_media_filename = None
            return

        if not os.path.isfile(filename):
            raise FileNotFoundError(f"File not found: {filename}")

        self.filename = os.path.realpath(filename)
        self.file = open(self.filename, "rb")

        # Get total bytes of the file
        self.file.seek(0, os.SEEK_END)
        self.total_bytes = self.file.tell()
        self.file.seek(0) # Reset file pointer to beginning

        # Determine temporary audio/video filenames based on the input file
        file_path, file_main_name = os.path.split(self.filename)
        base_name_no_ext = os.path.splitext(file_main_name)[0]

        self.audio_filename = os.path.join(
            self.temp_dir,
            f"{base_name_no_ext}.wav"
        )
        self.video_filename = os.path.join(
            self.temp_dir,
            f"{base_name_no_ext}.mp4" # Default video output format
        )
        self.combined_media_filename = os.path.join(
            self.temp_dir,
            f"{base_name_no_ext}_combined.mp4" # Default combined output format
        )


    def get_file_bytes(self, address, count):
        """
        Reads a specified number of bytes from the current binary file
        starting at a given address. This remains a core BinaryWaterfall
        method as it directly interacts with the file handle.
        """
        self.file.seek(address)
        return self.file.read(count)

    def cleanup(self):
        """Cleans up all temporary files and closes the main file."""
        self.close_file()
        self.delete_audio()
        self.delete_video()
        self.delete_combined_media()
        try:
            shutil.rmtree(self.temp_dir) # Remove the main temporary directory
        except Exception:
            # Ignore errors if temp_dir is already removed or inaccessible
            pass

    # --- Delegated Audio Methods (wrap calls to lib.audio) ---
    def delete_audio(self):
        """Delegates audio file deletion to the audio module."""
        audio._delete_audio(self)

    def compute_audio(self):
        """Delegates audio computation to the audio module."""
        audio._compute_audio(self)

    def set_audio_settings(self, num_channels, sample_bytes, sample_rate, volume):
        """Delegates setting audio parameters and recomputing audio to the audio module."""
        audio._set_audio_settings(self, num_channels, sample_bytes, sample_rate, volume)

    # --- Delegated Video Methods (wrap calls to lib.video) ---
    def set_color_format(self, color_format_string):
        """Delegates color format setting to the video module."""
        video._set_color_format(self, color_format_string)

    def get_address(self, ms):
        """Delegates address calculation to the video module."""
        return video._get_address(self, ms)

    def get_playhead_row(self):
        """Delegates playhead row calculation to the video module."""
        return video._get_playhead_row(self)

    # _invert_byte is a utility function in lib.video, not a method of BW
    # def invert_byte(self, b): return video._invert_byte(b)

    def get_frame_bytestring(self, ms):
        """Delegates raw frame bytestring generation to the video module."""
        return video._get_frame_bytestring(self, ms)

    def get_frame_image(self, ms):
        """Delegates PIL Image generation to the video module."""
        return video._get_frame_image(self, ms)

    def set_dims(self, width, height):
        """Delegates dimension setting to the video module."""
        video._set_dims(self, width, height)

    def set_flip(self, flip_v, flip_h):
        """Delegates flip options setting to the video module."""
        video._set_flip(self, flip_v, flip_h)

    def set_alignment(self, alignment):
        """Delegates alignment setting to the video module."""
        video._set_alignment(self, alignment)

    def set_playhead_visible(self, playhead_visible):
        """Delegates playhead visibility setting to the video module."""
        video._set_playhead_visible(self, playhead_visible)

    def set_video_fps(self, video_fps):
        """Sets the video frame rate."""
        if video_fps <= 0:
            raise ValueError("Video FPS must be greater than 0")
        self.video_fps = video_fps

    def generate_video(self, progress_callback=None):
        """Delegates video generation to the video module."""
        self.delete_video() # Ensure any previous video is cleared
        video._generate_video(self, self.video_fps, self.video_filename, progress_callback)

    def delete_video(self):
        """Delegates video file deletion to the video module."""
        video._cleanup_video(self)
        self.video_filename = os.path.join( # Reset to default path if file removed
            self.temp_dir,
            f"{os.path.splitext(os.path.basename(self.filename or 'temp'))[0]}.mp4"
        )

    def delete_combined_media(self):
        """Deletes the combined video/audio file."""
        if self.combined_media_filename is None:
            return
        try:
            os.remove(self.combined_media_filename)
        except FileNotFoundError:
            pass
        # Reset combined_media_filename to its default calculated path
        self.combined_media_filename = os.path.join(
            self.temp_dir,
            f"{os.path.splitext(os.path.basename(self.filename or 'temp'))[0]}_combined.mp4"
        )

    def combine_media(self, progress_callback=None):
        """
        Combines the generated video and audio files into a single output file using FFmpeg.
        Requires FFmpeg to be installed and accessible in the system's PATH.
        """
        if self.video_filename is None or not os.path.exists(self.video_filename):
            raise ValueError("Video file not generated. Please generate video first.")
        if self.audio_filename is None or not os.path.exists(self.audio_filename):
            raise ValueError("Audio file not generated. Please compute audio first.")

        self.delete_combined_media() # Clean up previous combined file

        output_path = self.combined_media_filename

        # FFmpeg command to combine video and audio
        # -i for input video, -i for input audio
        # -c:v copy copies video stream without re-encoding
        # -c:a aac encodes audio to AAC (common for MP4)
        # -y overwrites output file
        ffmpeg_command = [
            "ffmpeg",
            "-y",
            "-i", self.video_filename,
            "-i", self.audio_filename,
            "-c:v", "copy",
            "-c:a", "aac",
            "-strict", "experimental", # Needed for some AAC encoders or older FFmpeg versions
            output_path
        ]

        if progress_callback:
            progress_callback(0, 1, "Combining video and audio with FFmpeg")

        try:
            subprocess.run(ffmpeg_command, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            raise RuntimeError(
                f"FFmpeg media combination failed: {e.stderr}"
                f"\nCommand: {' '.join(ffmpeg_command)}"
                f"\nStdout: {e.stdout}"
            )
        except FileNotFoundError:
            raise RuntimeError("FFmpeg not found. Please ensure FFmpeg is installed and in your system's PATH.")

        if progress_callback:
            progress_callback(1, 1, "Media combined successfully")


# ============== Streamlit App =============

def main():
    st.set_page_config(
        page_title="Binary Waterfall",
        page_icon="🌊",
        layout="wide"
    )

    st.title("🌊 Binary Waterfall")
    st.markdown("A Raw Data Media Player - View any file as audio and images!")

    # Initialize session state variables
    if 'bw' not in st.session_state:
        st.session_state.bw = None
    if 'audio_data' not in st.session_state: # This variable is not strictly necessary anymore with the new audio handling
        st.session_state.audio_data = None
    if 'file_loaded' not in st.session_state:
        st.session_state.file_loaded = False
    if 'temp_file' not in st.session_state:
        st.session_state.temp_file = None
    if 'uploaded_file_name' not in st.session_state:
        st.session_state.uploaded_file_name = None
    if 'video_generated' not in st.session_state:
        st.session_state.video_generated = False
    if 'combined_media_generated' not in st.session_state:
        st.session_state.combined_media_generated = False

    # Sidebar - Settings
    st.sidebar.header("📁 File")
    uploaded_file = st.sidebar.file_uploader("Upload a binary file", type=None)

    st.sidebar.header("🎨 Video Settings")

    col1, col2 = st.sidebar.columns(2)
    with col1:
        width = st.number_input("Width", min_value=4, max_value=512, value=48)
    with col2:
        height = st.number_input("Height", min_value=4, max_value=512, value=48)

    color_format = st.sidebar.text_input("Color Format", value="bgrx")
    st.sidebar.markdown("""
    **Color codes:** r=Red, g=Green, b=Blue, w=Grayscale, x=Unused  
    **Capitalize to invert:** R, G, B, W
    """)

    flip_v = st.sidebar.checkbox("Flip Vertical", value=True)
    flip_h = st.sidebar.checkbox("Flip Horizontal", value=False)

    alignment = st.sidebar.selectbox("Alignment", ["Start", "End", "Middle"], index=2)
    alignment_map = {"Start": 0, "End": 1, "Middle": 2} # Map string selection to integer code
    playhead_visible = st.sidebar.checkbox("Show Playhead", value=True)

    video_fps = st.sidebar.number_input("Video FPS", min_value=1, max_value=60, value=25)


    st.sidebar.header("🔊 Audio Settings")

    col1, col2 = st.sidebar.columns(2)
    with col1:
        sample_rate = st.selectbox("Sample Rate", [8000, 16000, 22050, 32000, 44100, 48000], index=3)
    with col2:
        num_channels = st.selectbox("Channels", [1, 2], index=0)

    sample_bytes = st.selectbox("Sample Size", [1, 2, 3, 4], index=0)
    volume = st.sidebar.slider("Volume", 0, 100, 100)

    # Process file when uploaded or settings changed
    if uploaded_file is not None:
        # Check if a new file has been uploaded or if the session state needs to be re-initialized
        if st.session_state.uploaded_file_name != uploaded_file.name:
            # Clean up previous temporary file and its directory if exists
            if st.session_state.temp_file and os.path.exists(os.path.dirname(st.session_state.temp_file)):
                try:
                    shutil.rmtree(os.path.dirname(st.session_state.temp_file), ignore_errors=True)
                except Exception:
                    pass # Ignore errors during cleanup

            # Save the new uploaded file to a new temporary location
            temp_dir_for_upload = tempfile.mkdtemp()
            temp_file_path = os.path.join(temp_dir_for_upload, uploaded_file.name)
            with open(temp_file_path, "wb") as f:
                f.write(uploaded_file.getvalue())

            st.session_state.temp_file = temp_file_path
            st.session_state.uploaded_file_name = uploaded_file.name
            st.session_state.file_loaded = False # Mark for re-initialization of BinaryWaterfall
            st.session_state.video_generated = False # Reset video state
            st.session_state.combined_media_generated = False # Reset combined media state


        # Create or update BinaryWaterfall instance
        try:
            if st.session_state.bw is None or not st.session_state.file_loaded:
                # Initialize BinaryWaterfall if not existing or new file loaded
                st.session_state.bw = BinaryWaterfall(
                    filename=st.session_state.temp_file,
                    width=width,
                    height=height,
                    color_format_string=color_format,
                    num_channels=num_channels,
                    sample_bytes=sample_bytes,
                    sample_rate=sample_rate,
                    volume=volume,
                    flip_v=flip_v,
                    flip_h=flip_h,
                    alignment=alignment_map[alignment],
                    playhead_visible=playhead_visible,
                    video_fps=video_fps
                )
                st.session_state.bw.compute_audio()
                st.session_state.file_loaded = True
            else:
                bw = st.session_state.bw # Assign bw local variable for use in this block
                # Update settings on existing BinaryWaterfall instance
                # Only recompute audio/video if relevant settings change
                if (bw.width != width or bw.height != height or bw.color_format != video._parse_color_format(color_format)["color_format"] or
                    bw.flip_v != flip_v or bw.flip_h != flip_h or bw.alignment != alignment_map[alignment] or
                    bw.playhead_visible != playhead_visible):
                    st.session_state.video_generated = False # Invalidate generated video if video settings change

                if (bw.num_channels != num_channels or bw.sample_bytes != sample_bytes or
                    bw.sample_rate != sample_rate or bw.volume != volume):
                    st.session_state.bw.set_audio_settings(num_channels, sample_bytes, sample_rate, volume)
                    st.session_state.video_generated = False # Also invalidate video if audio duration changes

                # Set new video-specific settings
                if bw.video_fps != video_fps:
                    bw.set_video_fps(video_fps)
                    st.session_state.video_generated = False # Invalidate video if FPS changes

                bw.set_dims(width, height)
                bw.set_color_format(color_format)
                bw.set_flip(flip_v, flip_h)
                bw.set_alignment(alignment_map[alignment])
                bw.set_playhead_visible(playhead_visible)

                st.session_state.combined_media_generated = False # Invalidate combined media on any setting change

        except Exception as e:
            st.error(f"Error processing file: {str(e)}")
            st.session_state.bw = None # Reset if an error occurred
            st.session_state.file_loaded = False


    # Main display area for the Binary Waterfall application
    if st.session_state.bw is not None and st.session_state.file_loaded:
        bw = st.session_state.bw # Shorthand for the BinaryWaterfall instance

        # Display file information metrics
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("File Size", f"{bw.total_bytes / 1024:.1f} KB" if bw.total_bytes is not None else "N/A")
        with col2:
            st.metric("Duration", f"{bw.audio_length_ms / 1000:.1f} sec" if bw.audio_length_ms is not None else "N/A")
        with col3:
            st.metric("Frame Size", f"{bw.width}x{bw.height}")

        # Playback controls
        st.subheader("🎮 Playback")

        col1, col2 = st.columns([2, 1])

        with col1:
            # Seek slider for position in milliseconds
            current_ms = st.slider(
                "Position (ms)",
                0,
                bw.audio_length_ms if bw.audio_length_ms else 0, # Max value is audio duration
                0, # Initial position
                key="seek_slider"
            )

        with col2:
            # Display current frame number (conceptual, not actual video frame)
            if bw.audio_length_ms is not None and bw.audio_length_ms > 0:
                # Calculate the current frame number for display based on the video FPS
                frame_interval_ms = (bw.audio_length_ms / (bw.audio_length_ms / 1000 * bw.video_fps)) if bw.video_fps > 0 else 0
                if frame_interval_ms > 0:
                    frame_num = int(current_ms / frame_interval_ms)
                else:
                    frame_num = 0
                st.text(f"Frame: {frame_num}")
            else:
                st.text("Frame: 0")

        # Display current generated frame image
        st.subheader("🖼️ Current Frame")

        try:
            frame_img = bw.get_frame_image(current_ms)

            # Resize image for display purposes while maintaining aspect ratio
            display_size = (400, 400)
            frame_img.thumbnail(display_size, Image.Resampling.LANCZOS) # Use LANCZOS for high-quality downsampling

            st.image(frame_img, caption=f"Frame at {current_ms}ms", width=400)

        except Exception as e:
            st.error(f"Error generating frame: {str(e)}")
            # Optionally, display a placeholder image or clear the image area

        # Audio playback widget
        st.subheader("🔊 Audio Playback")
        if bw.audio_filename and os.path.exists(bw.audio_filename):
            with open(bw.audio_filename, "rb") as f:
                audio_bytes = f.read()
            st.audio(audio_bytes, format="audio/wav")
        else:
            st.info("Audio not yet generated or file not found. Change audio settings or upload a file.")


        # Export and Generation Options
        st.subheader("💾 Generate & Export")

        # Column for frame/audio downloads
        col_frame_audio, col_video_combine = st.columns(2)

        with col_frame_audio:
            st.markdown("##### Instant Downloads")
            if st.button("Export Current Frame as PNG"):
                img_buffer = BytesIO()
                # Ensure frame_img exists from previous render or re-generate
                # This 'frame_img' is from the display logic above
                if 'frame_img' in locals() and frame_img is not None:
                    frame_img.save(img_buffer, format="PNG")
                    st.download_button(
                        label="Download Current Frame",
                        data=img_buffer.getvalue(),
                        file_name="binary_waterfall_frame.png",
                        mime="image/png",
                        key="download_frame_btn"
                    )
                else:
                    st.warning("Please navigate to a frame first.")

            if st.button("Export Audio as WAV"):
                if bw.audio_filename and os.path.exists(bw.audio_filename):
                    with open(bw.audio_filename, "rb") as f:
                        audio_data = f.read()
                    st.download_button(
                        label="Download Audio File",
                        data=audio_data,
                        file_name=os.path.basename(bw.audio_filename),
                        mime="audio/wav",
                        key="download_audio_btn"
                    )
                else:
                    st.warning("Audio file not available for download.")

        # Column for video generation and combination
        with col_video_combine:
            st.markdown("##### Video Generation")

            # Progress bar for video generation
            video_progress_text = st.empty()
            video_progress_bar = st.progress(0)

            def update_video_progress(current, total, message):
                progress_value = current / total if total > 0 else 0
                video_progress_bar.progress(progress_value, text=f"{message} ({current}/{total})")
                video_progress_text.text(f"Status: {message}")

            if st.button("Generate Video (.mp4)", disabled=st.session_state.video_generated):
                try:
                    with st.spinner("Generating video... This may take a while for large files."):
                        bw.generate_video(progress_callback=update_video_progress)
                    st.session_state.video_generated = True
                    st.session_state.combined_media_generated = False # Invalidate combined if video regenerated
                    st.success("Video generated successfully!")
                except Exception as e:
                    st.error(f"Error generating video: {e}")
                finally:
                    video_progress_bar.progress(0) # Reset
                    video_progress_text.empty()

            if st.session_state.video_generated and bw.video_filename and os.path.exists(bw.video_filename):
                with open(bw.video_filename, "rb") as f:
                    video_data = f.read()
                st.download_button(
                    label="Download Raw Video (.mp4)",
                    data=video_data,
                    file_name=os.path.basename(bw.video_filename),
                    mime="video/mp4",
                    key="download_raw_video_btn"
                )
                st.video(video_data) # Display generated video


            st.markdown("---")
            st.markdown("##### Combine Audio & Video")

            # Progress bar for combination
            combine_progress_text = st.empty()
            combine_progress_bar = st.progress(0)

            def update_combine_progress(current, total, message):
                progress_value = current / total if total > 0 else 0
                combine_progress_bar.progress(progress_value, text=f"{message} ({current}/{total})")
                combine_progress_text.text(f"Status: {message}")

            # Ensure both audio and video are generated before enabling combine button
            combine_disabled = not (st.session_state.video_generated and bw.audio_filename and os.path.exists(bw.audio_filename))
            if st.button("Combine Video + Audio (.mp4)", disabled=combine_disabled or st.session_state.combined_media_generated):
                try:
                    with st.spinner("Combining media..."):
                        bw.combine_media(progress_callback=update_combine_progress)
                    st.session_state.combined_media_generated = True
                    st.success("Media combined successfully!")
                except Exception as e:
                    st.error(f"Error combining media: {e}")
                finally:
                    combine_progress_bar.progress(0) # Reset
                    combine_progress_text.empty()

            if st.session_state.combined_media_generated and bw.combined_media_filename and os.path.exists(bw.combined_media_filename):
                with open(bw.combined_media_filename, "rb") as f:
                    combined_data = f.read()
                st.download_button(
                    label="Download Combined Media (.mp4)",
                    data=combined_data,
                    file_name=os.path.basename(bw.combined_media_filename),
                    mime="video/mp4",
                    key="download_combined_media_btn"
                )
                st.video(combined_data) # Display combined video


    else:
        # Placeholder message when no file is loaded
        st.info("👆 Please upload a binary file to get started!")

        # Example explanation
        st.markdown("### Example")
        st.markdown("""
        Binary Waterfall visualizes any file as a waterfall of colors:
        - Each byte becomes a pixel color
        - The file is also converted to audio
        - Navigate through the file using the slider
        
        Try uploading:
        - An image file (jpg, png)
        - An executable (.exe)
        - Any other binary file!
        """)

if __name__ == "__main__":
    main() 