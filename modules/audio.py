import os
import wave
import shutil
import math
import pydub

def _delete_audio(bw_instance):
    """Deletes the temporary audio file associated with the BinaryWaterfall instance."""
    if bw_instance.audio_filename is None:
        return
    try:
        os.remove(bw_instance.audio_filename)
    except FileNotFoundError:
        pass

def _compute_audio(bw_instance):
    """Computes the audio representation of the binary file for the BinaryWaterfall instance."""
    if bw_instance.filename is None:
        bw_instance.audio_length_ms = None
        return

    _delete_audio(bw_instance)

    # Create WAV file
    with wave.open(bw_instance.audio_filename, "wb") as f:
        f.setnchannels(bw_instance.num_channels)
        f.setsampwidth(bw_instance.sample_bytes)
        f.setframerate(bw_instance.sample_rate)
        # The main file handle (bw_instance.file) is owned by BinaryWaterfall
        bw_instance.file.seek(0)
        for chunk in iter(lambda: bw_instance.file.read(4096), b""):
            f.writeframesraw(chunk)

    # Apply volume if not default
    if bw_instance.volume != 100:
        factor = bw_instance.volume / 100
        audio_segment = pydub.AudioSegment.from_file(bw_instance.audio_filename, format="wav")
        # pydub.audio_segment.ratio_to_db converts a linear amplitude ratio to decibels
        audio_segment = audio_segment + pydub.audio_segment.ratio_to_db(factor)
        temp_filename = bw_instance.audio_filename + ".temp"
        audio_segment.export(temp_filename, format="wav")
        _delete_audio(bw_instance) # Delete the original un-volumed file
        shutil.move(temp_filename, bw_instance.audio_filename) # Replace with volumed file

    # Get audio length
    audio_length = pydub.AudioSegment.from_file(bw_instance.audio_filename).duration_seconds
    bw_instance.audio_length_ms = math.ceil(audio_length * 1000)

def _set_audio_settings(bw_instance, num_channels, sample_bytes, sample_rate, volume):
    """
    Sets audio playback settings and recomputes the audio for the BinaryWaterfall instance.
    """
    if num_channels not in [1, 2]:
        raise ValueError("Invalid number of audio channels, must be either 1 or 2")
    if sample_bytes not in [1, 2, 3, 4]:
        raise ValueError("Invalid sample size (bytes), must be either 1, 2, 3, or 4")
    if sample_rate < 1:
        raise ValueError("Invalid sample rate, must be at least 1")
    if volume < 0 or volume > 100:
        raise ValueError("Volume must be between 0 and 100")

    bw_instance.num_channels = num_channels
    bw_instance.sample_bytes = sample_bytes
    bw_instance.sample_rate = sample_rate
    bw_instance.volume = volume

    # Recompute audio with new settings
    _compute_audio(bw_instance)

