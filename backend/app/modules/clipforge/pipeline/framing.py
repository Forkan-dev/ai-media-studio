"""Wide video -> vertical Short, following the clip's frames: each frame holds from its time until the next one.
crop: a 9:16 part (position + zoom), panning smoothly into it when `glide` is set; fit: the whole picture on a
blurred copy of itself. Builds the FFmpeg filter; the preview and the final video both use it."""
from pydantic import BaseModel, Field

from app.modules.clipforge.models import MAX_ZOOM, FrameMode
from app.modules.clipforge.pipeline.cut import Cut

GLIDE_SECONDS = 0.6  # a glide's pan from the frame before
FIT_LOOK = "boxblur=20:2,eq=brightness=-0.15"  # the background behind a fitted picture


class Frame(BaseModel):
    at: float = Field(ge=0)  # seconds in the source video
    mode: FrameMode = FrameMode.CROP
    x: float = Field(0.5, ge=0, le=1)  # 0 = left edge, 1 = right edge
    y: float = Field(0.5, ge=0, le=1)  # 0 = top, 1 = bottom (only moves when zoomed in)
    zoom: float = Field(1.0, ge=1, le=MAX_ZOOM)
    glide: bool = False


def parts(frames: list[Frame], cut: Cut) -> list[Frame]:
    """The frames of the cut, `at` in seconds of the joined video. The first one starts at 0: the frame in effect
    at the start (the last one before it, else the first one); frames after the end are left out. A frame inside
    a removed part starts where it was cut (the later one wins when two land on the same second)."""
    frames = sorted(frames, key=lambda f: f.at) or [Frame(at=cut.start)]
    before = [f for f in frames if f.at <= cut.start]
    ps = [(before[-1] if before else frames[0]).model_copy(update={"at": 0.0, "glide": False})]
    for f in frames:
        if not cut.start < f.at < cut.end:
            continue
        at = cut.to_output(f.at)
        if at <= ps[-1].at:  # same second as the part before: this frame replaces it
            ps[-1] = f.model_copy(update={"at": ps[-1].at, "glide": f.glide and len(ps) > 1})
        elif at < cut.length:
            ps.append(f.model_copy(update={"at": at}))
    return ps


def _glides(ps: list[Frame], i: int) -> bool:
    return ps[i].glide and ps[i].mode == ps[i - 1].mode == FrameMode.CROP


def curve(ps: list[Frame], key: str, t: str) -> str:
    """FFmpeg expression: `key` (x, y or zoom) at time `t`; a glide eases from the frame before."""
    value = [round(getattr(p, key), 4) for p in ps]
    expr = str(value[-1])
    for i in reversed(range(1, len(ps))):
        a = ps[i].at
        if _glides(ps, i):
            g = min(GLIDE_SECONDS, (ps[i + 1].at if i + 1 < len(ps) else float("inf")) - a)
            p = f"min(1,({t}-{a})/{g:.3f})"
            expr = f"if(lt({t},{a + g:.3f}),{value[i - 1]}+({value[i] - value[i - 1]:.4f})*{p}*{p}*(3-2*{p}),{expr})"
        expr = f"if(lt({t},{a}),{value[i - 1]},{expr})"
    return expr


def _crop(ps: list[Frame], w: int, h: int, aspect: float, fps: int) -> str:
    """zoompan zooms (keeping the wide shape, at the output height), then crop takes the 9:16 part.
    The same x (0-1) in both puts the part at x of the picture's free width."""
    zx, zy, zz = (curve(ps, k, "it") for k in ("x", "y", "zoom"))
    wide = round(h * aspect / 2) * 2
    return (f"zoompan=z='{zz}':x='(iw-iw/zoom)*({zx})':y='(ih-ih/zoom)*({zy})':d=1:s={wide}x{h}:fps={fps},"
            f"crop={w}:{h}:x='(iw-ow)*({curve(ps, 'x', 't')})':y=0,setpts=N/{fps}/TB")


def _fit(w: int, h: int, fps: int) -> str:
    return (f"split[fb][ff];[fb]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},{FIT_LOOK}[bg];"
            f"[ff]scale={w}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setpts=N/{fps}/TB")


def vertical(frames: list[Frame], cut: Cut, size: tuple[int, int], aspect: float,
             fps: int, src: str = "0:v", out: str = "v") -> str:
    """Filter graph: [src] (start..end of the source, wide, `aspect` = width / height) -> [out] the kept parts,
    joined, vertical at `size`, `fps`."""
    w, h = size
    ps = parts(frames, cut)
    keep = cut.select()
    head = f"[{src}]fps={fps}" + (f",select='{keep}',setpts=N/{fps}/TB" if keep else "") + ",setsar=1"
    fit = [(p.at, ps[i + 1].at if i + 1 < len(ps) else cut.length) for i, p in enumerate(ps)
           if p.mode == FrameMode.FIT]
    if not fit:
        return f"{head},{_crop(ps, w, h, aspect, fps)}[{out}]"
    if len(fit) == len(ps):
        return f"{head},{_fit(w, h, fps)}[{out}]"
    when = "+".join(f"between(t,{a},{b - 0.001:.3f})" for a, b in fit)
    return (f"{head},split[c][f];[c]{_crop(ps, w, h, aspect, fps)}[cv];[f]{_fit(w, h, fps)}[fv];"
            f"[cv][fv]overlay=0:0:enable='{when}'[{out}]")
