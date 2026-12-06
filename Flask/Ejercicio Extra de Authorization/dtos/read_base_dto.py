from pydantic import BaseModel, ConfigDict, Field, ValidationError
from datetime import datetime

class ReadBaseDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)