from pathlib import PurePath

from django.conf import settings


MAX_AUDIO_BYTES = 10 * 1024 * 1024


def validated_audio_mime(file):
    if not settings.ENABLE_CALL_AUDIO:
        raise ValueError('Audio uploads are disabled.')
    if not 0 < file.size <= MAX_AUDIO_BYTES:
        raise ValueError('Audio must be non-empty and no larger than 10 MiB.')

    file.seek(0)
    try:
        header = file.read(4096)
    finally:
        file.seek(0)

    extension = PurePath(file.name).suffix.lower()
    if extension == '.wav' and header.startswith(b'RIFF') and header[8:12] == b'WAVE':
        return 'audio/wav'
    if extension == '.webm' and header.startswith(b'\x1a\x45\xdf\xa3') and b'webm' in header[:256]:
        return 'audio/webm'
    if extension == '.m4a' and header[4:8] == b'ftyp':
        return 'audio/mp4'
    if extension == '.ogg' and header.startswith(b'OggS') and (b'OpusHead' in header or b'vorbis' in header):
        return 'audio/ogg'
    if extension == '.flac' and header.startswith(b'fLaC'):
        return 'audio/flac'
    if extension == '.aac' and len(header) >= 7 and header[0] == 0xff and header[1] & 0xf6 == 0xf0:
        return 'audio/aac'
    if extension == '.mp3' and (header.startswith(b'ID3') or (
        len(header) >= 4 and header[0] == 0xff and header[1] & 0xe6 == 0xe2
    )):
        return 'audio/mpeg'
    raise ValueError('The file does not match a supported audio format.')
