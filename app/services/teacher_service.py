
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models.models import Teacher, Review
from app.schemas.schemas import TeacherProfile
from fastapi import HTTPException, status
import math
from app.ml.tutor_recommender import predict_tutor_score


def haversine_distance(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate distance between two points in kilometers"""
    R = 6371  # Earth's radius in kilometers

    lat1_rad = math.radians(lat1)
    lng1_rad = math.radians(lng1)
    lat2_rad = math.radians(lat2)
    lng2_rad = math.radians(lng2)

    dlat = lat2_rad - lat1_rad
    dlng = lng2_rad - lng1_rad

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1_rad)
        * math.cos(lat2_rad)
        * math.sin(dlng / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c


def get_all_teachers(db: Session):
    teachers = db.query(Teacher).filter(Teacher.is_verified == True).all()

    result = []

    for teacher in teachers:

        review_count = (
            db.query(Review)
            .filter(Review.teacher_id == teacher.id)
            .count()
        )

        avg_rating = (
            db.query(func.avg(Review.rating))
            .filter(Review.teacher_id == teacher.id)
            .scalar()
        )

        result.append(
            {
                "id": teacher.id,
                "name": teacher.name,
                "email": teacher.email,
                "phone": teacher.phone,
                "profile_photo_url": teacher.profile_photo_url,
                "experience": teacher.experience,
                "subjects": teacher.subjects,
                "hourly_fee": teacher.hourly_fee,
                "address": teacher.address,
                "latitude": teacher.latitude,
                "longitude": teacher.longitude,
                "is_verified": teacher.is_verified,
                "rating": avg_rating if avg_rating else None,
                "review_count": review_count,
            }
        )

    return result


def get_teacher_by_id(db: Session, teacher_id: int):

    teacher = (
        db.query(Teacher)
        .filter(
            Teacher.id == teacher_id,
            Teacher.is_verified == True
        )
        .first()
    )

    if not teacher:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher not found"
        )

    review_count = (
        db.query(Review)
        .filter(Review.teacher_id == teacher.id)
        .count()
    )

    avg_rating = (
        db.query(func.avg(Review.rating))
        .filter(Review.teacher_id == teacher.id)
        .scalar()
    )

    return {
        "id": teacher.id,
        "name": teacher.name,
        "email": teacher.email,
        "phone": teacher.phone,
        "profile_photo_url": teacher.profile_photo_url,
        "experience": teacher.experience,
        "subjects": teacher.subjects,
        "hourly_fee": teacher.hourly_fee,
        "address": teacher.address,
        "latitude": teacher.latitude,
        "longitude": teacher.longitude,
        "is_verified": teacher.is_verified,
        "rating": avg_rating if avg_rating else None,
        "review_count": review_count,
    }


def update_teacher_profile(db: Session, teacher_id: int, profile_data: TeacherProfile):

    teacher = db.query(Teacher).filter(Teacher.id == teacher_id).first()

    if not teacher:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Teacher not found"
        )

    update_data = profile_data.dict(exclude_unset=True)

    for field, value in update_data.items():
        if value is not None:
            setattr(teacher, field, value)

    db.commit()
    db.refresh(teacher)

    return teacher


def get_teachers_nearby(
    db: Session,
    lat: float,
    lng: float,
    radius: float = 5,
    subject: str = "",
    maxPrice: float = 999999,
):
    # Get all verified teachers
    teachers = db.query(Teacher).filter(Teacher.is_verified == True).all()

    # Get review count and average rating for all teachers in ONE query
    review_stats = (
        db.query(
            Review.teacher_id,
            func.count(Review.id).label("review_count"),
            func.avg(Review.rating).label("avg_rating")
        )
        .group_by(Review.teacher_id)
        .all()
    )

    # Store review information in a dictionary
    review_data = {
        teacher_id: {
            "review_count": review_count,
            "avg_rating": avg_rating
        }
        for teacher_id, review_count, avg_rating in review_stats
    }

    result = []

    for teacher in teachers:

        if teacher.latitude is None or teacher.longitude is None:
            continue

        distance = haversine_distance(
            lat,
            lng,
            teacher.latitude,
            teacher.longitude,
        )

        # Distance filter
        if distance > radius:
            continue

        # Subject filter
        if subject.strip():
            if not teacher.subjects or subject.lower() not in teacher.subjects.lower():
                continue

        # Price filter
        if teacher.hourly_fee > maxPrice:
            continue

        # Get review information from dictionary
        stats = review_data.get(
            teacher.id,
            {
                "review_count": 0,
                "avg_rating": None
            }
        )

        ml_score = predict_tutor_score(
           rating=stats["avg_rating"] or 0,
           review_count=stats["review_count"],
           experience=teacher.experience or 0,
           distance=distance,
           hourly_fee=teacher.hourly_fee
        )

        result.append(
            {
                "id": teacher.id,
                "name": teacher.name,
                "email": teacher.email,
                "phone": teacher.phone,
                "profile_photo_url": teacher.profile_photo_url,
                "experience": teacher.experience,
                "subjects": teacher.subjects,
                "hourly_fee": teacher.hourly_fee,
                "address": teacher.address,
                "latitude": teacher.latitude,
                "longitude": teacher.longitude,
                "is_verified": teacher.is_verified,
                "rating": stats["avg_rating"],
                "distance": distance,
                "review_count": stats["review_count"],
                "ml_score": ml_score,
            }
        )

    # Sort nearest teachers first
    result.sort(key=lambda x: x["ml_score"], reverse=True)

    return result