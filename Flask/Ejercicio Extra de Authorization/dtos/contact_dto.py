from pydantic import Field
from dtos.read_base_dto import ReadBaseDTO
from dtos.input_base_dto import InputBaseDTO

class ContactDTO(ReadBaseDTO):
    id: int
    user_id: int
    name: str
    phone: str
    email: str

class ContactCreateDTO(InputBaseDTO):
    name: str = Field(
        min_length = 1,
        max_length = 100
    )
    phone: str | None = Field(
        min_length = 1,
        max_length = 50
    )
    email: str | None = Field(
        min_length = 1,
        max_length = 100
    ) 

class ContactUpdateDTO(InputBaseDTO):
    name: str | None = Field(
        min_length = 1,
        max_length = 100
    )
    phone: str | None = Field(
        min_length = 1,
        max_length = 50
    )
    email: str | None = Field(
        min_length = 1,
        max_length = 100
    ) 