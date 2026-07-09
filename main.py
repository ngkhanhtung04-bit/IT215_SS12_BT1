from datetime import datetime, timezone
from typing import Any, Optional
import fastapi
from fastapi import FastAPI, HTTPException, Request, Depends, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import create_engine, Column, Integer, String, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker, Session

DATABASE_URL = "mysql+pymysql://root:password@localhost:3306/parking_db"

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class ParkingSlotModel(Base):
    __tablename__ = "parking_slots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slot_code = Column(String(50), nullable=False, unique=True)
    zone_name = Column(String(255), nullable=False)
    max_weight = Column(Integer, nullable=False)
    is_available = Column(Boolean, default=True)


Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class ParkingSlotCreate(BaseModel):
    slot_code: str = Field(..., description="Mã vị trí đỗ xe")
    zone_name: str = Field(..., description="Tên khu vực")
    max_weight: int = Field(..., description="Tải trọng tối đa (kg)")

    @field_validator("zone_name")
    @classmethod
    def validate_zone_name(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError(
                "Tên khu vực không được rỗng và phải có ít nhất 3 ký tự"
            )
        return stripped

    @field_validator("max_weight")
    @classmethod
    def validate_max_weight(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Tải trọng tối đa phải là số nguyên lớn hơn 0")
        return value


def format_response(
    status_code: int,
    message: str,
    error: Optional[str],
    data: Any,
    path: str,
) -> dict:
    return {
        "statusCode": status_code,
        "message": message,
        "error": error,
        "data": data,
        "path": path,
        "timestamp": datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z"),
    }


app = FastAPI(title="Hệ thống Quản lý Bãi đỗ xe Công nghệ")


@app.post(
    "/parking-slots", status_code=status.HTTP_201_CREATED, response_model=None
)
def create_parking_slot(
    payload: ParkingSlotCreate, request: Request, db: Session = Depends(get_db)
):
    existing_slot = (
        db.query(ParkingSlotModel)
        .filter(ParkingSlotModel.slot_code == payload.slot_code)
        .first()
    )
    if existing_slot:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mã vị trí '{payload.slot_code}' đã tồn tại trên hệ thống",
        )

    try:
        new_slot = ParkingSlotModel(
            slot_code=payload.slot_code,
            zone_name=payload.zone_name,
            max_weight=payload.max_weight,
        )
        db.add(new_slot)
        db.commit()
        db.refresh(new_slot)

        data_resp = {
            "id": new_slot.id,
            "slot_code": new_slot.slot_code,
            "zone_name": new_slot.zone_name,
            "max_weight": new_slot.max_weight,
            "is_available": new_slot.is_available,
        }
        return format_response(
            status_code=201,
            message="Thêm vị trí đỗ xe thành công",
            error=None,
            data=data_resp,
            path=request.url.path,
        )

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi hệ thống: {str(e)}",
        )


@app.get("/parking-slots", response_model=None)
def get_all_parking_slots(request: Request, db: Session = Depends(get_db)):
    slots = db.query(ParkingSlotModel).all()

    list_data = [
        {
            "id": slot.id,
            "slot_code": slot.slot_code,
            "zone_name": slot.zone_name,
            "max_weight": slot.max_weight,
            "is_available": slot.is_available,
        }
        for slot in slots
    ]

    return format_response(
        status_code=200,
        message="Lấy danh sách vị trí thành công",
        error=None,
        data=list_data,
        path=request.url.path,
    )


@app.get("/parking-slots/{slot_id}", response_model=None)
def get_parking_slot_detail(
    slot_id: int, request: Request, db: Session = Depends(get_db)
):
    slot = (
        db.query(ParkingSlotModel)
        .filter(ParkingSlotModel.id == slot_id)
        .first()
    )

    if not slot:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parking slot not found",
        )

    data_resp = {
        "id": slot.id,
        "slot_code": slot.slot_code,
        "zone_name": slot.zone_name,
        "max_weight": slot.max_weight,
        "is_available": slot.is_available,
    }

    return format_response(
        status_code=200,
        message="Lấy thông tin chi tiết thành công",
        error=None,
        data=data_resp,
        path=request.url.path,
    )


@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    error_phrase = "Internal Error"
    if exc.status_code == 404:
        error_phrase = "Not Found"
    elif exc.status_code == 400:
        error_phrase = "Bad Request"

    return fastapi.responses.JSONResponse(
        status_code=exc.status_code,
        content=format_response(
            status_code=exc.status_code,
            message=exc.detail,
            error=error_phrase,
            data=None,
            path=request.url.path,
        ),
    )
