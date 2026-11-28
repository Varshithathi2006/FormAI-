from pydantic import BaseModel


class DocumentStatus(BaseModel):
    ready: bool
    filename: str
