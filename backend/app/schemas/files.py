from typing import Annotated

from pydantic import BaseModel, StringConstraints

# Server-generated. The strict pattern also keeps keys from ever reaching outside the folder.
FileKey = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class FileStored(BaseModel):
    file_key: str
    size_bytes: int
    sha256: str
    # Characters of text read from the PDF's own text layer. 0 means none was found (a scan):
    # the file is stored but search and the assistant cannot use it. There is no OCR.
    text_chars: int = 0
