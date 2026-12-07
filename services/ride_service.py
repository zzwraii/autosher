"""
Слой логики (Services): старт и завершение поездки, расчёт стоимости.
Logic layer: ride start and finish, cost calculation.

Время начала и конца фиксирует только сервер, поэтому клиент не может «подкрутить» стоимость.
Start and end times are recorded by the server only, so the client cannot tamper with the cost.
"""
import math

from database import db, Booking
from database.models import utc_now
from .booking_service import get_user_booking
from .errors import ServiceError

# Сколько минут включено в пакетные тарифы. / Minutes included in package tariffs.
PACKAGE_MINUTES = {
    'hour': 120,    # «Пакет 2 часа» / "2 hours" package
    'day': 24 * 60,  # «Сутки» / "Day" package
}


def billed_minutes(seconds):
    """
    Оплачиваемые минуты: каждая начатая минута, минимум одна.
    Billed minutes: every started minute counts, at least one.
    """
    return max(1, math.ceil(max(0, seconds) / 60))


def calculate_cost(car, tariff, minutes):
    """
    Рассчитать стоимость поездки в рублях.
    Calculate the ride cost in RUB.

    minute — минуты × цена за минуту.
    hour/day — цена пакета, а минуты сверх пакета — по поминутной цене.
    minute — minutes × per-minute price.
    hour/day — package price, minutes beyond the package at the per-minute price.

    :param car: Car
    :param tariff: 'minute' | 'hour' | 'day'
    :param minutes: оплачиваемые минуты / billed minutes
    :return: стоимость, ₽ (int) / cost, RUB (int)
    """
    if tariff == 'hour':
        return car.price_hour + max(0, minutes - PACKAGE_MINUTES['hour']) * car.price_per_min
    if tariff == 'day':
        return car.price_day + max(0, minutes - PACKAGE_MINUTES['day']) * car.price_per_min
    return minutes * car.price_per_min


def get_active_ride(user):
    """
    Текущая активная поездка пользователя (или None).
    The user's current active ride (or None).
    """
    return Booking.query.filter_by(user_id=user.id, status=Booking.STATUS_ACTIVE).first()


def ride_snapshot(booking):
    """
    Состояние поездки для API: бронь + прошедшее время + текущая стоимость по серверным часам.
    Ride state for the API: booking + elapsed time + current cost by the server clock.
    """
    end = booking.finished_at or utc_now()
    elapsed_seconds = int((end - booking.started_at).total_seconds()) if booking.started_at else 0
    minutes = billed_minutes(elapsed_seconds)
    data = booking.to_dict()
    data.update({
        'elapsedSeconds': elapsed_seconds,
        'currentMinutes': minutes,
        'currentCost': booking.total_cost if booking.total_cost is not None
        else calculate_cost(booking.car, booking.tariff, minutes),
    })
    return data


def start_ride(user, booking_id):
    """
    Начать поездку по подтверждённой брони; время старта ставит сервер.
    Start a ride for a confirmed booking; the server sets the start time.

    :raises ServiceError: 409, если уже есть активная поездка или бронь не в статусе confirmed
                          409 if a ride is already active or the booking is not confirmed
    """
    booking = get_user_booking(user, booking_id)
    active = get_active_ride(user)
    if active and active.id != booking.id:
        raise ServiceError('У вас уже есть активная поездка', status=409)
    if booking.status == Booking.STATUS_ACTIVE:
        return booking
    if booking.status != Booking.STATUS_CONFIRMED:
        raise ServiceError('Эту поездку нельзя начать', status=409)
    booking.status = Booking.STATUS_ACTIVE
    booking.started_at = utc_now()
    db.session.commit()
    return booking


def finish_ride(user, booking_id=None):
    """
    Завершить поездку: зафиксировать время конца, длительность и итоговую стоимость.
    Finish a ride: record end time, duration and final cost.

    Если booking_id не передан — завершается текущая активная поездка.
    If booking_id is omitted, the current active ride is finished.

    :raises ServiceError: 404/409, если активной поездки нет / if there is no active ride
    """
    booking = get_user_booking(user, booking_id) if booking_id is not None else get_active_ride(user)
    if booking is None:
        raise ServiceError('Активной поездки нет', status=404)
    if booking.status != Booking.STATUS_ACTIVE:
        raise ServiceError('Поездка не активна', status=409)
    booking.finished_at = utc_now()
    elapsed_seconds = (booking.finished_at - booking.started_at).total_seconds()
    booking.duration_minutes = billed_minutes(elapsed_seconds)
    booking.total_cost = calculate_cost(booking.car, booking.tariff, booking.duration_minutes)
    booking.status = Booking.STATUS_COMPLETED
    db.session.commit()
    return booking
