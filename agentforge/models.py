from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class Task(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: Literal['retail','engineering']
    prompt: str = Field(min_length=1,max_length=2000)
    budget: int = Field(default=800,ge=1,le=100000)
    firmness: int = Field(default=6,ge=1,le=10)
    hot: bool = False
    motion_sensitive: bool = False
    position: Literal['side','back','stomach','mixed'] = 'side'
    incident: Literal['none','catalog_unavailable','high_latency','queue_backlog'] = 'none'
