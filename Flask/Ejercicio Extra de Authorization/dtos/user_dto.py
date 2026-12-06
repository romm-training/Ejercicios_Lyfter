from pydantic import BaseModel, ConfigDict, Field, ValidationError
from dtos.read_base_dto import ReadBaseDTO
from dtos.input_base_dto import InputBaseDTO
from dtos.contact_dto import ContactDTO

class UserDTO(ReadBaseDTO):
    id: int
    username: str
    role: str
    contacts: list[ContactDTO]

class UserCreateDTO(InputBaseDTO):
    username: str = Field(
        min_length = 5,
        max_length = 30
    )
    password: str = Field(
        min_length = 8,
        max_length = 255
    )

class UserUpdateDTO(InputBaseDTO):
    username: str | None = Field(
        default=None,
        min_length = 5,
        max_length = 30
    )
    password: str = Field(
        default=None,
        min_length = 30,
        max_length = 255
    )

class UserLoginDTO(InputBaseDTO):
    username: str
    password: str