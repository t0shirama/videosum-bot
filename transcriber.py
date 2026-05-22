import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def transcribe_audio(audio_path: str) -> str:
    """Transcribe audio using Whisper. Handles large files by chunking."""
    file_size_mb = os.path.getsize(audio_path) / (1024 * 1024)

    if file_size_mb > 24:
        return transcribe_chunked(audio_path)

    with open(audio_path, "rb") as f:
        response = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            response_format="text"
        )
    return response.strip() if isinstance(response, str) else response.text.strip()


def transcribe_chunked(audio_path: str) -> str:
    """Split audio into chunks and transcribe each."""
    import subprocess
    import tempfile
    import os

    chunk_dir = tempfile.mkdtemp()
    chunk_duration = 600  # 10 minutes per chunk

    # Split with ffmpeg
    chunk_pattern = os.path.join(chunk_dir, "chunk_%03d.mp3")
    subprocess.run([
        "ffmpeg", "-i", audio_path,
        "-f", "segment",
        "-segment_time", str(chunk_duration),
        "-c", "copy",
        chunk_pattern,
        "-y", "-loglevel", "quiet"
    ], check=True)

    chunks = sorted([
        os.path.join(chunk_dir, f)
        for f in os.listdir(chunk_dir)
        if f.startswith("chunk_")
    ])

    transcripts = []
    for chunk_path in chunks:
        with open(chunk_path, "rb") as f:
            response = client.audio.transcriptions.create(
                model="whisper-1",
                file=f,
                response_format="text"
            )
        text = response.strip() if isinstance(response, str) else response.text.strip()
        transcripts.append(text)
        os.unlink(chunk_path)

    os.rmdir(chunk_dir)
    return " ".join(transcripts)
