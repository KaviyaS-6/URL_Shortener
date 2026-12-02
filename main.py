import os
import hashlib
import re
import logging
from time import perf_counter
from datetime import date, datetime, time, timedelta, timezone

from fastapi import FastAPI, HTTPException, Query, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, HttpUrl, field_validator
from pymongo.errors import DuplicateKeyError
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from bson import ObjectId
from bson.errors import InvalidId
import jwt

from database import client, collection, click_events, users
from models import generate_code
from auth import hash_password, verify_password, create_access_token, decode_access_token, ACCESS_TOKEN_EXPIRE_MINUTES


logger = logging.getLogger(__name__)


app = FastAPI(
    title="URL Shortener API",
    description="A backend service for creating and managing short URLs.",
    version="2.1.0",
)
frontend_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

configured_origins = os.getenv("FRONTEND_ORIGINS", "")

frontend_origins.extend(
    origin.strip()
    for origin in configured_origins.split(",")
    if origin.strip()
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        user_id = decode_access_token(token)
        user = users.find_one({"_id": ObjectId(user_id)})
    except (jwt.InvalidTokenError, InvalidId, TypeError, ValueError):
        user = None

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


class URLRequest(BaseModel):
    long_url: HttpUrl
    custom_code: str | None = Field(default=None, min_length=3, max_length=30)

    @field_validator("custom_code")
    @classmethod
    def validate_custom_code(cls, value):
        if value is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise ValueError(
                "Custom code can contain only letters, numbers, underscores and hyphens"
            )
        return value


@app.get("/")
def home():
    return {"message": "URL Shortener API is running"}



@app.post("/shorten", status_code=201)
def shorten_url(
    request: URLRequest,
    current_user: dict = Depends(get_current_user),
):
    long_url = str(request.long_url)
    owner_id = str(current_user["_id"])
    created_at = datetime.now(timezone.utc)
    base_url = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")

    def make_response(short_code: str):
        return {
            "short_url": f"{base_url}/{short_code}",
            "short_code": short_code,
        }

    # Automatic links are deduplicated per account and destination.
    dedup_key = hashlib.sha256(
        f"{owner_id}:{long_url}".encode("utf-8")
    ).hexdigest()

    if not request.custom_code:
        existing_link = collection.find_one({"dedup_key": dedup_key})

        if existing_link:
            return make_response(existing_link["short_code"])

    def save_link(short_code: str, include_dedup_key: bool = False):
        document = {
            "long_url": long_url,
            "short_code": short_code,
            "clicks": 0,
            "owner_id": owner_id,
            "created_at": created_at,
        }

        if include_dedup_key:
            document["dedup_key"] = dedup_key

        collection.insert_one(document)

    if request.custom_code:
        short_code = request.custom_code

        try:
            save_link(short_code)
        except DuplicateKeyError:
            raise HTTPException(
                status_code=409,
                detail="Custom code already exists",
            )

        return make_response(short_code)

    # MongoDB's unique dedup index handles simultaneous requests.
    for _ in range(5):
        short_code = generate_code()

        try:
            save_link(short_code, include_dedup_key=True)
            return make_response(short_code)

        except DuplicateKeyError:
            # If another request created this destination first,
            # return its link instead of creating another one.
            existing_link = collection.find_one({"dedup_key": dedup_key})

            if existing_link:
                return make_response(existing_link["short_code"])

            # Otherwise, the generated short code collided.
            continue

    raise HTTPException(
        status_code=503,
        detail="Unable to generate a unique short code. Please try again.",
    )
@app.get("/links")
def get_my_links(current_user: dict = Depends(get_current_user)):
    owner_id = str(current_user["_id"])

    links = collection.find(
        {"owner_id": owner_id},
        {"_id": 0, "long_url": 1, "short_code": 1,
         "clicks": 1, "created_at": 1},
    ).sort("created_at", -1)

    base_url = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")

    return {
        "links": [
            {
                **link,
                "short_url": f"{base_url}/{link['short_code']}",
            }
            for link in links
        ]
    }


@app.get("/stats/{short_code}")
def get_stats(
    short_code: str,
    current_user: dict = Depends(get_current_user),
):
    data = collection.find_one({
        "short_code": short_code,
        "owner_id": str(current_user["_id"]),
    })

    if not data:
        raise HTTPException(
            status_code=404,
            detail="Short URL not found",
        )

    return {
        "long_url": data["long_url"],
        "short_code": data["short_code"],
        "clicks": data.get("clicks", 0),
    }


@app.get("/analytics/{short_code}")
def get_analytics(
    short_code: str,
    days: int = Query(default=7, ge=1, le=90),
    current_user: dict = Depends(get_current_user),
):
    data = collection.find_one({
        "short_code": short_code,
        "owner_id": str(current_user["_id"]),
    })

    if not data:
        raise HTTPException(
            status_code=404,
            detail="Short URL not found",
        )

    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=days - 1)
    start_datetime = datetime.combine(
        start_date,
        time.min,
        tzinfo=timezone.utc,
    )

    pipeline = [
        {
            "$match": {
                "short_code": short_code,
                "clicked_at": {"$gte": start_datetime},
            }
        },
        {
            "$group": {
                "_id": {
                    "$dateToString": {
                        "format": "%Y-%m-%d",
                        "date": "$clicked_at",
                        "timezone": "UTC",
                    }
                },
                "clicks": {"$sum": 1},
            }
        },
    ]

    results = click_events.aggregate(pipeline)
    clicks_by_date = {
        item["_id"]: item["clicks"]
        for item in results
    }

    daily_clicks = [
        {
            "date": (start_date + timedelta(days=offset)).isoformat(),
            "clicks": clicks_by_date.get(
                (start_date + timedelta(days=offset)).isoformat(),
                0,
            ),
        }
        for offset in range(days)
    ]

    return {
        "short_code": short_code,
        "total_clicks": data.get("clicks", 0),
        "period_days": days,
        "daily_clicks": daily_clicks,
    }


def record_click(short_code: str):
    """Atomically record a click and retry transient transaction failures."""

    def transaction_operation(session):
        event_start = perf_counter()

        click_events.insert_one(
            {
                "short_code": short_code,
                "clicked_at": datetime.now(timezone.utc),
            },
            session=session,
        )

        click_events_ms = (perf_counter() - event_start) * 1000

        update_start = perf_counter()

        collection.update_one(
            {"short_code": short_code},
            {"$inc": {"clicks": 1}},
            session=session,
        )

        counter_update_ms = (perf_counter() - update_start) * 1000

        return click_events_ms, counter_update_ms

    try:
        with client.start_session() as session:
            click_events_ms, counter_update_ms = session.with_transaction(
                transaction_operation
            )

        print(
            f"Background analytics | event_insert={click_events_ms:.2f}ms "
            f"| click_update={counter_update_ms:.2f}ms"
        )

    except Exception:
        logger.exception(
            "Background analytics transaction failed for short code %s",
            short_code,
        )


@app.get("/{short_code}")
def redirect_url(
    short_code: str,
    background_tasks: BackgroundTasks,
):
    lookup_start = perf_counter()
    data = collection.find_one({"short_code": short_code})
    lookup_ms = (perf_counter() - lookup_start) * 1000

    if not data:
        raise HTTPException(
            status_code=404,
            detail="Short URL not found",
        )

    background_tasks.add_task(record_click, short_code)

    print(f"Redirect lookup time | {lookup_ms:.2f}ms")

    return RedirectResponse(url=data["long_url"], status_code=307)


# -------------------- Authentication --------------------


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):
        value = value.strip().lower()

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Please provide a valid email address")

        return value


@app.post("/auth/register", status_code=201)
def register_user(request: RegisterRequest):
    user = {
        "email": request.email,
        "password_hash": hash_password(request.password),
        "created_at": datetime.now(timezone.utc),
    }

    try:
        result = users.insert_one(user)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists",
        )

    return {
        "message": "Account created successfully",
        "user": {
            "id": str(result.inserted_id),
            "email": request.email,
        },
    }


@app.post("/auth/login")
def login_user(form_data: OAuth2PasswordRequestForm = Depends()):
    email = form_data.username.strip().lower()
    user = users.find_one({"email": email})

    if not user or not verify_password(
        form_data.password,
        user["password_hash"],
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(str(user["_id"]))

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


@app.get("/auth/me")
def get_me(current_user: dict = Depends(get_current_user)):
    return {
        "id": str(current_user["_id"]),
        "email": current_user["email"],
    }
