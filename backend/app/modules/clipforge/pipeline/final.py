"""Clip step 5: the Short. First the intro: a blurred still of the first frame while the commentator says what
is coming; then the gameplay (vertical), its sound (bed) turned down while the commentator talks, and
word-by-word captions of the commentary. Writes final.mp4."""
from pathlib import Path

import numpy as np
import soundfile as sf

from app.core.clients.captions import merge_punctuation, write_ass
from app.core.clients.whisper import Word, transcribe_words
from app.modules.clipforge.config import Look
from app.modules.clipforge.pipeline import commentary
from app.modules.clipforge.pipeline.cut import Cut
from app.modules.clipforge.pipeline.framing import Frame, vertical
from app.modules.clipforge.pipeline.media import aspect, ffmpeg
from app.modules.clipforge.pipeline.separate import BED

VOICE, CAPTIONS, FINAL = "voice.wav", "captions.ass", "final.mp4"
DUCK_FADE = 0.15  # seconds the game sound takes to go down / up around a line
FPS = 30
INTRO_LOOK = "boxblur=20:2,eq=brightness=-0.12"  # the still under the intro: soft and darker, captions pop


def timed(lines: list[commentary.Line]) -> list[commentary.Line]:
    """Lines with `at` in seconds of the final video (the reactions come after the intro part)."""
    pre = commentary.preroll(lines)
    return [l if l.intro else l.model_copy(update={"at": round(pre + l.at, 2)}) for l in lines]


def voice_track(folder: Path, lines: list[commentary.Line], length: float) -> Path:
    """All lines in one file, each at its time."""
    sr = sf.info(str(commentary.path(folder, 0))).samplerate if lines else 24000  # no lines: silence
    track = np.zeros(int(length * sr), dtype=np.float32)
    for i, line in enumerate(lines):
        audio, _ = sf.read(commentary.path(folder, i), dtype="float32")
        audio = audio.mean(axis=1) if audio.ndim > 1 else audio
        a = int(line.at * sr)
        part = audio[: max(0, len(track) - a)]
        track[a:a + len(part)] += part
    sf.write(folder / VOICE, track, sr)
    return folder / VOICE


def caption_words(folder: Path, lines: list[commentary.Line]) -> list[Word]:
    words: list[Word] = []
    for i, line in enumerate(lines):
        for w in transcribe_words(commentary.path(folder, i), language="en", script=line.text):
            words.append(Word(w.text, round(line.at + w.start, 2), round(line.at + w.end, 2)))
    return merge_punctuation(words)


def duck(lines: list[commentary.Line], level: float) -> str:
    """FFmpeg volume expression: `level` while any line plays, full volume otherwise."""
    talking = "+".join(f"between(t,{l.at - DUCK_FADE:.2f},{l.at + l.seconds + DUCK_FADE:.2f})" for l in lines)
    return f"volume='if({talking or 0},{level},1)':eval=frame"


def video_filter(pre: float, look: Look, captions: Path, framed: str) -> str:
    """The gameplay, vertical (`framed`: the framing graph, ending in [g]); with an intro part
    (`pre` seconds of its first frame, blurred) before it."""
    if pre <= 0:
        return f"{framed};[g]ass={captions}[v]"
    return (f"{framed};[g]split[s][m];"
            f"[s]trim=end_frame=1,loop=loop=-1:size=1:start=0,trim=duration={pre:.2f},"
            f"setpts=N/{FPS}/TB,{INTRO_LOOK}[i];"
            f"[m]setpts=PTS-STARTPTS[g];[i][g]concat=n=2:v=1:a=0,ass={captions}[v]")


def render_final(video: Path, cut: Cut, frames: list[Frame], folder: Path, look: Look) -> Path:
    lines = commentary.load(folder)
    pre = commentary.preroll(lines)
    total = pre + cut.length
    bed = folder / BED
    bed_seconds = sf.info(str(bed)).duration
    if abs(bed_seconds - cut.length) > 0.5:  # e.g. the removed parts changed after the audio step ran
        raise RuntimeError(f"The game sound is {bed_seconds:.1f} s but the cut is {cut.length:.1f} s: "
                           "separate the audio again")
    lines = timed(lines)
    voice = voice_track(folder, lines, total)
    captions = write_ass(caption_words(folder, lines), folder / CAPTIONS, size=(look.width, look.height),
                         font_size=look.caption_font_size, max_words=look.caption_max_words)
    delay = int(pre * 1000)  # the game sound starts with the gameplay
    framed = vertical(frames, cut, (look.width, look.height), aspect(video), FPS, out="g")
    ffmpeg("-ss", f"{cut.start:.2f}", "-to", f"{cut.end:.2f}", "-i", str(video), "-i", str(bed), "-i", str(voice),
           "-filter_complex",
           f"{video_filter(pre, look, captions, framed)};"
           f"[1:a]adelay={delay}:all=1,{duck(lines, look.duck_volume)}[b];[2:a]volume={look.voice_volume}[c];"
           "[b][c]amix=inputs=2:duration=longest:normalize=0[a]",
           "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(folder / FINAL))
    (folder / CAPTIONS).unlink()
    return folder / FINAL
