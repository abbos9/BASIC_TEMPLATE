from datetime import datetime, timedelta
from typing import Annotated
import urllib.parse
import secrets
import smtplib
from email.mime.text import MIMEText

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from sqlalchemy.future import select

from jose import JWTError, jwt

# --- Internal imports ---
from database import get_db
from tables.users import UsersTable
from schemas import auth_schema as schemas_users
from config import settings
from utils.state_storage import state_storage


# --- Security setup ---
bcrypt_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_bearer = HTTPBearer()
db_dependency = Annotated[Session, Depends(get_db)]


# --- Google OAuth redirect ---
def generate_google_oauth_redirect_uri():
    random_state = secrets.token_urlsafe(16)
    state_storage.add(random_state)

    query_params = {
        "client_id": settings.OUATH_GOOGLE_CLIENT_ID,
        "redirect_uri": "http://localhost:3000/auth/google",
        "response_type": "code",
        "scope": " ".join([
            "https://www.googleapis.com/auth/drive",
            "https://www.googleapis.com/auth/calendar",
            "openid",
            "profile",
            "email",
        ]),
        "access_type": "offline",
        "state": random_state,
    }

    query_string = urllib.parse.urlencode(query_params, quote_via=urllib.parse.quote)
    base_url = "https://accounts.google.com/o/oauth2/v2/auth"
    return f"{base_url}?{query_string}"


# --- JWT helpers ---
def create_access_token(username: str, user_id: int, expires_delta: timedelta):
    payload = {
        "sub": username,
        "id": user_id,
        "exp": datetime.utcnow() + expires_delta,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def authenticate_user(db: Session, username: str, password: str):
    db_user = db.query(UsersTable).filter(UsersTable.username == username).first()
    if not db_user or not bcrypt_context.verify(password, db_user.password):
        return False
    return db_user


def decode_jwt(token: str):
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError as e:
        print(f"Error decoding token: {e}")
        return None
    except Exception as e:
        print(f"Unexpected error: {e}")
        return None


# --- JWT Bearer auth ---
class JWTBearer(HTTPBearer):
    def __init__(self, auto_error: bool = True):
        super().__init__(auto_error=auto_error)

    async def __call__(self, request: Request, session: Session = Depends(get_db)):
        credentials: HTTPAuthorizationCredentials = await super().__call__(request)
        if credentials:
            if credentials.scheme != "Bearer":
                raise HTTPException(status_code=403, detail="Invalid authentication scheme.")
            if not self.verify_jwt(credentials.credentials):
                raise HTTPException(status_code=403, detail="Invalid or expired token.")
            
            payload = decode_jwt(token=credentials.credentials)
            user = session.query(UsersTable).filter(UsersTable.id == payload.get("id")).first()
            if user is None:
                raise HTTPException(status_code=403, detail="Invalid authorization code.")
            return user

        raise HTTPException(status_code=403, detail="Invalid authorization code.")

    def get_user_data(self, token: str, db: Session = Depends(get_db)):
        try:
            payload = decode_jwt(token)
            username: str = payload.get("sub")
            user_id: int = payload.get("id")
            role: str = payload.get("role")

            if not username or not user_id or not role:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not validate user.")
            
            db_user = db.query(UsersTable).filter(UsersTable.id == user_id).first()
            if db_user is None:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not validate user.")
            
            return schemas_users.UserResponseSchema.from_orm(db_user)
        except JWTError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not validate user.")

    def verify_jwt(self, jwtoken: str) -> bool:
        return decode_jwt(token=jwtoken) is not None


# --- Role-based auth ---
class JWTHandler(JWTBearer):
    def __init__(self, auto_error: bool = True):
        super().__init__(auto_error=auto_error)

    def get_employee(current_user: schemas_users.UserResponseSchema = Depends(JWTBearer())):
        if current_user.role != "employee":
            raise HTTPException(status_code=403, detail="You do not have permission to perform this action.")
        return current_user

    def get_user(current_user: schemas_users.UserResponseSchema = Depends(JWTBearer())):
        if current_user.role not in ["user"]:
            raise HTTPException(status_code=403, detail="You do not have permission to perform this action.")
        return current_user


# --- Email verification ---
def send_email(to_email: str, token: str):
    verification_link = f"http://127.0.0.1:9000/auth/verify-email?token={token}"
    subject = "Verify Your Email"
    body = f"Click the link below to verify your email:\n\n{verification_link}"

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = settings.EMAIL_SENDER
    msg["To"] = to_email

    try:
        with smtplib.SMTP(settings.SMTP_SERVER, settings.SMTP_PORT) as server:
            server.starttls()
            server.login(settings.EMAIL_SENDER, settings.SMTP_PASSWORD)
            server.sendmail(settings.EMAIL_SENDER, to_email, msg.as_string())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Email sending failed: {str(e)}")


async def send_verification_email_code(session, email: str):
    result = session.execute(select(UsersTable).where(UsersTable.email == email))
    user = result.scalar()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if user.is_active:
        return {"message": "Email is already verified"}

    expiration = datetime.utcnow() + timedelta(hours=1)
    token = jwt.encode({"sub": email, "exp": expiration}, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

    send_email(email, token)
    return {"message": f"Verification email sent to {user.email}!"}


async def verify_email_func(session, token: str):
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        email = payload.get("sub")

        if not email:
            raise HTTPException(status_code=400, detail="Invalid token")

        result = session.execute(select(UsersTable).where(UsersTable.email == email))
        user = result.scalar()

        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        if user.is_active:
            return {"message": "Email is already verified"}

        user.is_active = True
        session.commit()
        return {"message": "Email verified successfully!"}

    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=400, detail="Verification link expired")
    except JWTError:
        raise HTTPException(status_code=400, detail="Invalid token")
