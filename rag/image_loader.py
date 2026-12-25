"""Read a scanned picture: a vision model writes out the text in it."""

import base64
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain.messages import HumanMessage
from langchain_core.documents import Document
from langsmith import traceable

from prompts.image_to_text_prompt import IMAGE_TO_TEXT_PROMPT

IMAGE_MODEL = "openai:gpt-5.4"

model = init_chat_model(IMAGE_MODEL)


@traceable(name="image to text")
def load_image(path: Path) -> list[Document]:
    """One Document with the text in the picture. A picture is one page, page 0."""
    mime_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    message = HumanMessage(
        content=[
            {"type": "text", "text": IMAGE_TO_TEXT_PROMPT},
            {
                "type": "image",
                "base64": base64.b64encode(path.read_bytes()).decode(),
                "mime_type": mime_type,
            },
        ]
    )
    text = model.invoke([message]).text
    return [Document(page_content=text, metadata={"source": path.name, "page": 0})]
