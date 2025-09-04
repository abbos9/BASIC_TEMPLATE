from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import aiohttp
from jose import jwt
import jwt

# --- Internal imports ---
from tables.users import UsersTable
from database import get_db
from utils import oauth_google as google_utils
from utils.state_storage import state_storage
from schemas import auth_schema as schemas_users
from config import settings


router = APIRouter(prefix="/auth")
db_dependency = Annotated[Session, Depends(get_db)]


# --- Google OAuth ---
@router.get("/google/url")
def get_google_oauth_redirect_uri():
    uri = google_utils.generate_google_oauth_redirect_uri()
    return RedirectResponse(url=uri, status_code=302)


@router.post("/google/callback")
async def handle_code(
    db: db_dependency,
    code: Annotated[str, Body()],
    state: Annotated[str, Body()],
):
    if state not in state_storage:
        raise HTTPException(status_code=400, detail="Invalid state parameter")
    print("✅ Стейт корректный")

    google_token_url = "https://oauth2.googleapis.com/token"

    async with aiohttp.ClientSession() as session:
        async with session.post(
            url=google_token_url,
            data={
                "client_id": settings.OUATH_GOOGLE_CLIENT_ID,
                "client_secret": settings.OUATH_GOOGLE_CLIENT_SECRET,
                "grant_type": "authorization_code",
                "redirect_uri": "http://localhost:3000/auth/google",
                "code": code,
            },
            ssl=False,
        ) as response:
            res = await response.json()
            print(f"{res=}")
            id_token = res["id_token"]
            access_token = res["access_token"]

            user_data = jwt.decode(
                id_token,
                algorithms=[settings.JWT_ALGORITHM],
                options={"verify_signature": False},
            )

    # --- Save or update user ---
    email = user_data.get("email")
    google_id = user_data.get("sub")
    picture = user_data.get("picture")
    first_name = user_data.get("given_name", user_data.get("name"))
    last_name = user_data.get("family_name", "")
    username = user_data.get("name")

    user = db.query(UsersTable).filter(UsersTable.email == email).first()

    if user:
        user.google_id = google_id
        user.picture = picture
        db.add(user)
        db.commit()
        db.refresh(user)
    else:
        new_user = UsersTable(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            password="",  # Google user → пароль не нужен
            is_active=True,
            google_id=google_id,
            picture=picture,
        )
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        user = new_user

    # --- Example: fetch Google Drive files ---
    async with aiohttp.ClientSession() as session:
        async with session.get(
            url="https://www.googleapis.com/drive/v3/files",
            headers={"Authorization": f"Bearer {access_token}"},
            ssl=False,
        ) as response:
            res = await response.json()
            print(f"{res=}")
            files = [item["name"] for item in res.get("files", [])]

    return {
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "google_id": user.google_id,
            "picture": user.picture,
        },
        "files": files,
    }


# --- Auth endpoints ---
@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(db: db_dependency, create_user_schema: schemas_users.CreateUserSchema):
    try:
        create_user_model = UsersTable(
            username=create_user_schema.username,
            password=google_utils.bcrypt_context.hash(create_user_schema.password),
            first_name=create_user_schema.first_name,
            last_name=create_user_schema.last_name,
            email=create_user_schema.email,
        )
        db.add(create_user_model)
        db.commit()
        db.refresh(create_user_model)
        return {"message": f"Successfully registered {create_user_schema.first_name} {create_user_schema.last_name}"}
    except IntegrityError as e:
        print(f"error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username, phone number, or email already exists"
        )


@router.post('/token/', response_model=schemas_users.TokenSchema, status_code=status.HTTP_201_CREATED)
async def signin_by_access_token(db: db_dependency, data: schemas_users.UserLoginSchema):
    user = google_utils.authenticate_user(db, data.username, data.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not validate user.")
    token = google_utils.create_access_token(
        user.username, user.id, timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    return {
        'access_token': token,
        'token_type': 'Bearer'
    }


@router.get("/me/", response_model=schemas_users.UserResponseSchema, status_code=status.HTTP_200_OK)
async def get_me(current_user: schemas_users.UserResponseSchema = Depends(google_utils.JWTBearer())):
    return current_user


@router.put("/password/change", status_code=status.HTTP_201_CREATED, response_model=schemas_users.UserResponseSchema)
async def change_password(
    db: db_dependency,
    user_ver: schemas_users.UserVerifications,
    current_user: schemas_users.UserResponseSchema = Depends(google_utils.JWTBearer())
):
    user = db.query(UsersTable).filter(UsersTable.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    
    if not google_utils.bcrypt_context.verify(user_ver.password, user.password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Wrong password")
    
    user.password = google_utils.bcrypt_context.hash(user_ver.new_password)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/send-verification-email")
async def send_verification_email(email: schemas_users.VerificationSchema, db: db_dependency):
    return await google_utils.send_verification_email_code(session=db, email=email.email)


@router.get("/verify-email")
async def verify_email(token: str, db: db_dependency):
    return await google_utils.verify_email_func(session=db, token=token)
