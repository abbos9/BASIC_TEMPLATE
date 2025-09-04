from pydantic import BaseModel, Field, EmailStr



class CreateUserSchema(BaseModel):
    username: str
    first_name:str
    last_name: str
    password: bytes
    email: EmailStr = Field(examples=['nigga@gmail.com'])
    class Config:
        from_attributes = True


class TokenSchema(BaseModel):
    access_token:str
    token_type:str

class UserResponseSchema(BaseModel):
    id: int
    username: str
    first_name:str
    last_name:str

    class Config:
        from_attributes = True


class UserLoginSchema(BaseModel):
    username:str
    password:str


class UserVerifications(BaseModel):
    password:str
    new_password: str = Field(min_length=6)


class VerificationSchema(BaseModel):
    email: EmailStr