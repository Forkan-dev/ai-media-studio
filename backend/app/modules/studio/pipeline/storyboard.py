"""Storyboard: script -> scenes. Code splits scenes and picks motion/transition; the LLM writes image prompts."""
import random
import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, create_model

from app.modules.studio.brand import Brand
from app.modules.studio.pipeline.fact_check import sentences
from app.core.prompts import render
from app.core.clients.llm import chat_json

MIN_SCENE_WORDS = 6  # shorter sentences are joined with the next one
MAX_CHARACTERS = 4

Emotion = Literal["calm", "curious", "happy", "excited", "confused", "nervous", "panicked", "shocked", "sad"]


class Scene(BaseModel):
    narration: str
    image_prompt: str  # subject only; the brand style is added at image generation
    motion: str
    transition: str  # transition INTO this scene (unused for the first scene)
    emotion: Emotion = "calm"  # how the line is spoken (voice intensity)
    style: str | None = None  # this scene's image style; None = the storyboard's style
    drawn: str | None = None  # "style|prompt" the current image was drawn with (None = not drawn yet)


class Storyboard(BaseModel):
    style: str  # image style name from the brand config; the default for every scene
    scenes: list[Scene]

    def style_of(self, scene: Scene) -> str:
        return scene.style or self.style

    def key(self, scene: Scene) -> str:
        """What an image depends on: if this differs from scene.drawn, the image is out of date."""
        return f"{self.style_of(scene)}|{scene.image_prompt}"

    def is_outdated(self, scene: Scene) -> bool:
        """The prompt or style changed after the image was drawn."""
        return scene.drawn is not None and scene.drawn != self.key(scene)

    def edit_scene(self, i: int, prompt: str | None = None, style: str | None = None) -> None:
        """Change scene i's prompt and/or style (the caller checks that the style exists in the brand).
        The storyboard's own style is stored as None, so changing the video style later still applies."""
        scene = self.scenes[i]
        if prompt and prompt.strip():
            scene.image_prompt = prompt.strip()
        if style:
            scene.style = None if style == self.style else style


MAX_TRIES = 3


class Character(BaseModel):
    """A story character besides the main one, described once so it looks the same in every scene."""
    name: str = Field(description="one ALL CAPS word used as a token in the prompts, e.g. BOSS")
    look: str = Field(description="what the character looks like: body, face, hair, clothes")


class Shot(BaseModel):
    image_prompt: str
    emotion: Emotion


def _shots_schema(count: int) -> type[BaseModel]:
    """Schema that forces exactly `count` shots (Ollama enforces min/max items)."""
    return create_model(
        "Shots",
        characters=(list[Character], Field(max_length=MAX_CHARACTERS)),
        shots=(list[Shot], Field(min_length=count, max_length=count)),
    )


def split_scenes(text: str) -> list[str]:
    """One sentence per scene; very short sentences are joined with the next."""
    scenes, pending = [], ""
    for s in sentences(text):
        pending = f"{pending} {s}".strip()
        if len(pending.split()) >= MIN_SCENE_WORDS:
            scenes.append(pending)
            pending = ""
    if pending:  # leftover short tail joins the last scene
        scenes[-1:] = [f"{scenes[-1]} {pending}"] if scenes else [pending]
    return scenes


CHARACTER_TOKEN = "MAIN_CHARACTER"
# phrases the model sometimes writes instead of the token (only "the ...": "a/small ..." are background figures)
CHARACTER_PHRASES = r"\bthe (?:main character|protagonist)\b"


def insert_character(prompt: str, character: str, others: list[Character] | None = None) -> str:
    """The code, not the LLM, writes the full character descriptions into every prompt."""
    prompt = re.sub(CHARACTER_PHRASES, CHARACTER_TOKEN, prompt, flags=re.IGNORECASE)
    for c in others or []:
        if c.name.isupper() and c.name != CHARACTER_TOKEN:
            prompt = re.sub(rf"\b{re.escape(c.name)}\b", c.look, prompt)
    return prompt.replace(CHARACTER_TOKEN, character)


def no_text(prompt: str) -> str:
    """Remove quoted text ('Subscribe', labeled "X"): SDXL cannot draw text."""
    cleaned = re.sub(r"\s*(?:labeled|labelled|reading|that says|saying|with the words?)?\s*['\"][^'\"]+['\"]",
                     "", prompt)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _pick_no_repeat(options: list[str], count: int) -> list[str]:
    picks: list[str] = []
    for _ in range(count):
        choices = [o for o in options if not picks or o != picks[-1]] or options
        picks.append(random.choice(choices))
    return picks


class _Prompt(BaseModel):
    image_prompt: str


def write_scene_prompt(brand: Brand, topic: str, sb: Storyboard, i: int, notes: str = "") -> str:
    """A new image prompt for scene i from its line and the scenes around it (same rules as the storyboard).
    `notes`: optional wishes from the human ("show it from above")."""
    def describe(j: int) -> str:
        if not 0 <= j < len(sb.scenes):
            return "(none)"
        return f'Line: "{sb.scenes[j].narration}"\nImage: {sb.scenes[j].image_prompt}'
    st = brand.images.style(sb.style_of(sb.scenes[i]))
    system = render(brand.prompt_folders, "scene_prompt", brand_name=brand.name, niche=brand.niche, topic=topic,
                    style=st.style, rules=render(brand.prompt_folders, "image_prompt_rules"),
                    before=describe(i - 1), line=sb.scenes[i].narration, after=describe(i + 1),
                    notes=f"Wishes from the creator: {notes}" if notes.strip() else "")
    prompt = chat_json(system, "Write the image prompt now.", _Prompt, temperature=0.7).image_prompt
    return insert_character(no_text(prompt), st.character)


def make_storyboard(brand: Brand, topic: str, narration: str, style: str | None = None) -> Storyboard:
    style = style or brand.images.default_style
    lines = split_scenes(narration)
    numbered = "\n".join(f"{i}. {line}" for i, line in enumerate(lines, 1))
    st = brand.images.style(style)
    system = render(brand.prompt_folders, "storyboard", brand_name=brand.name, niche=brand.niche,
                    topic=topic, scenes=numbered, others=st.others, style=st.style,
                    rules=render(brand.prompt_folders, "image_prompt_rules"))
    schema = _shots_schema(len(lines))
    for attempt in range(1, MAX_TRIES + 1):
        try:
            result = chat_json(system, f"Write the characters and all {len(lines)} shots now.", schema,
                               temperature=0.7)
            break
        except ValidationError:
            if attempt == MAX_TRIES:
                raise

    motions = _pick_no_repeat(brand.look.motions, len(lines))
    transitions = _pick_no_repeat(brand.look.transitions, len(lines))
    return Storyboard(style=style, scenes=[
        Scene(narration=n, image_prompt=insert_character(no_text(shot.image_prompt), st.character,
                                                         result.characters),
              motion=m, transition=t, emotion=shot.emotion)
        for n, shot, m, t in zip(lines, result.shots, motions, transitions)
    ])
