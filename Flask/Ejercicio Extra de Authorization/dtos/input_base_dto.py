from pydantic import BaseModel, ConfigDict, Field, ValidationError

class InputBaseDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")
