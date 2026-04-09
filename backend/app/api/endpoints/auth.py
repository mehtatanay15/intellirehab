from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from datetime import timedelta, datetime
import traceback

from app.schemas.user import UserCreate, UserLogin, Token
from app.services.auth_service import get_password_hash, verify_password, create_access_token, create_refresh_token
from app.db.session import db
from app.models.user import User

router = APIRouter()

ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7 # 7 days

@router.post("/register", response_model=Token)
async def register(user: UserCreate):
    try:
        print(f"Received registration data: {user.model_dump()}")
        
        user_in_db = await db.users.find_one({"email": user.email})
        if user_in_db:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )
        hashed_password = get_password_hash(user.password)
        
        user_doc = user.model_dump(exclude={"password"})
        user_doc["password_hash"] = hashed_password
        user_doc["role"] = "patient"
        user_doc["verified"] = False
        user_doc["onboarding_complete"] = False
        user_doc["created_at"] = datetime.utcnow()
        user_doc["updated_at"] = datetime.utcnow()
        
        print(f"Inserting user document: {user_doc}")
        
        new_user_result = await db.users.insert_one(user_doc)
        
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        refresh_token_expires = timedelta(minutes=REFRESH_TOKEN_EXPIRE_MINUTES)
        
        access_token = create_access_token(
            data={"sub": user.email}, expires_delta=access_token_expires
        )
        refresh_token = create_refresh_token(
            data={"sub": user.email}, expires_delta=refresh_token_expires
        )
        
        response_data = {
            "access_token": access_token, 
            "refresh_token": refresh_token, 
            "token_type": "bearer", 
            "user_id": str(new_user_result.inserted_id),
            "onboarding_complete": False,
            "fullName": user.fullName,
            "email": user.email
        }
        
        print(f"Returning response: {response_data}")
        
        return response_data
    except HTTPException:
        raise
    except Exception as e:
        print(f"Registration error: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Registration failed: {str(e)}"
        )


@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    try:
        user = await db.users.find_one({"email": form_data.username})
        if not user or not verify_password(form_data.password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        refresh_token_expires = timedelta(minutes=REFRESH_TOKEN_EXPIRE_MINUTES)
        
        access_token = create_access_token(
            data={"sub": user["email"]}, expires_delta=access_token_expires
        )
        refresh_token = create_refresh_token(
            data={"sub": user["email"]}, expires_delta=refresh_token_expires
        )
        
        return {
            "access_token": access_token, 
            "refresh_token": refresh_token, 
            "token_type": "bearer", 
            "user_id": str(user["_id"]),
            "onboarding_complete": user.get("onboarding_complete", False),
            "fullName": user.get("fullName", ""),
            "email": user.get("email", "")
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"Login error: {str(e)}")
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Login failed: {str(e)}"
        )
