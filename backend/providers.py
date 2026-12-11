import base64
from .grounding import proposal
import json
import os
import re
from typing import Protocol

import httpx
from pydantic import BaseModel, Field

from .db import STORE


class Observation(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    frame_id: str


class Response(BaseModel):
    observations: list[Observation] = Field(max_length=6)
    limitation: str = Field(min_length=1, max_length=600)


class Provider(Protocol):
    model: str

    def answer(self, project: str, question: str, frames: list[dict]) -> dict: ...

    def select_claims(self, question: str, evidence: list[dict], images: dict[int,bytes]) -> tuple[list,dict]: ...


class Gemini:
    def __init__(self, model, key):
        self.model = model
        self.key = key

    def answer(self, project, question, frames):
        parts = [{"text": question}]
        for frame in frames:
            raw = (STORE / project / (frame["id"] + ".jpg")).read_bytes()
            parts.extend([{"text": f'{frame["id"]} at {frame["seconds"]} seconds'},
                          {"inline_data":{"mime_type":"image/jpeg","data":base64.b64encode(raw).decode()}}])
        prompt = ("Answer the football question using only these sampled images. Return JSON with observations "
                  "(array of {text,frame_id}) and limitation (string). Cite only supplied IDs. "
                  "Abstain with an empty array if unsupported. Describe visible facts only. "
                  "Avoid numeric claims, player names, possession, intent, or inferred events between frames.")
        payload = self.generate(prompt,parts)
        result = Response.model_validate_json(payload["candidates"][0]["content"]["parts"][-1]["text"])
        lookup = {f["id"]:f for f in frames}
        observations = [dict(text=o.text, **lookup[o.frame_id]) for o in result.observations
                        if o.frame_id in lookup and not re.search(r"\d", o.text)]
        return {"observations":observations,"limitation":result.limitation,
                "usage":payload.get("usageMetadata",{}),"model":self.model}

    def generate(self,prompt,parts):
        response = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                              headers={"x-goog-api-key":self.key}, timeout=60,
                              json={"systemInstruction":{"parts":[{"text":prompt}]},
                                    "contents":[{"parts":parts}],
                                    "generationConfig":{"responseMimeType":"application/json","temperature":0}})
        response.raise_for_status()
        return response.json()

    def select_claims(self,question,evidence,images):
        parts=[{"text":question}]
        for index,raw in sorted(images.items()):
            parts.extend([{"text":f"Source frame {index}"},
                          {"inline_data":{"mime_type":"image/jpeg","data":base64.b64encode(raw).decode()}}])
        for e in evidence:
            options=[dict(claim=proposal(e,f),meaning=f["text"],start=f["start"],support=f["support"]) for f in e["facts"]]
            parts.append({"text":json.dumps(dict(frame=e["frame_index"],shot=e["shot"],seconds=e["seconds"],
                         calibration=e["calibration"],image_size=e["size"],detections=e["detections"],options=options))})
        prompt=("Answer the football question by selecting and ordering up to six supported claims. Inspect the "
                "source images and structured observations. Omit a detector claim when the picture contradicts it. "
                "Return JSON with one field, claims, an array of exact claim objects from the options. "
                "Choose relevant measurements and supported changes between moments. Choose an empty array "
                "when the requested interpretation cannot be grounded. Never add free text, numbers or citations.")
        payload=self.generate(prompt,parts)
        parsed=json.loads(payload["candidates"][0]["content"]["parts"][-1]["text"])
        picks=parsed["claims"]
        if not isinstance(picks,list) or len(picks)>6:
            raise ValueError("Invalid claim selection.")
        return picks,payload.get("usageMetadata",{})


def configured():
    model = os.getenv("GEMINI_MODEL","")
    key = os.getenv("GEMINI_API_KEY","")
    if os.getenv("AI_PROVIDER","off").lower() == "gemini" and key and re.fullmatch(r"[\w.-]+", model):
        return Gemini(model, key)
    return None

