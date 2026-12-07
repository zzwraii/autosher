"""
Слой представления (Presentation) бэкенда: REST API в формате JSON.
Backend presentation layer: JSON REST API.

Здесь только разбор HTTP-запроса и формирование ответа; вся логика — в services/.
Only HTTP request parsing and response building live here; all logic is in services/.
"""
import json
from functools import wraps

from flask import Blueprint, current_app, jsonify, request, session

from services import auth_service, booking_service, car_service, ride_service
from services.errors import ServiceError

# Blueprint со всеми эндпоинтами /api/*. / Blueprint holding all /api/* endpoints.
api = Blueprint('api', __name__, url_prefix='/api')

# Ключ в cookie-сессии, где лежит id вошедшего пользователя.
# Session key holding the logged-in user's id.
SESSION_USER_KEY = 'user_id'


def _json_body():
    """
    Прочитать JSON-тело запроса.
    Read the JSON request body.

    Требуем Content-Type: application/json — обычная HTML-форма с чужого сайта
    не может отправить такой запрос без CORS-preflight (базовая защита от CSRF).
    We require Content-Type: application/json — a plain HTML form from another site
    cannot send that without a CORS preflight (basic CSRF protection).

    :raises ServiceError: 415, если тело не JSON-объект / 415 if the body is not a JSON object
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ServiceError('Ожидается JSON-объект (Content-Type: application/json)', status=415)
    return data


def _current_user():
    """
    Пользователь из cookie-сессии (или None).
    The user from the session cookie (or None).
    """
    return auth_service.get_user(session.get(SESSION_USER_KEY))


def login_required(view):
    """
    Декоратор: пускает только авторизованных и передаёт user первым аргументом.
    Decorator: allows authorised users only and passes user as the first argument.
    """
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = _current_user()
        if user is None:
            raise ServiceError('Необходимо войти в аккаунт', status=401)
        return view(user, *args, **kwargs)
    return wrapper


@api.errorhandler(ServiceError)
def handle_service_error(error):
    """
    Превратить ServiceError в JSON {"error": "..."} с нужным HTTP-кодом.
    Turn a ServiceError into JSON {"error": "..."} with the proper HTTP code.
    """
    return jsonify({'error': error.message}), error.status


# ===== AUTH / АВТОРИЗАЦИЯ =====

@api.post('/register')
def register():
    """
    POST /api/register — регистрация. Тело: {name, email, password}. Ответ 201: {user}.
    POST /api/register — sign up. Body: {name, email, password}. Response 201: {user}.
    """
    data = _json_body()
    user = auth_service.register_user(data.get('name'), data.get('email'), data.get('password'))
    session.clear()
    session[SESSION_USER_KEY] = user.id
    return jsonify({'user': user.to_dict()}), 201


@api.post('/login')
def login():
    """
    POST /api/login — вход. Тело: {email, password}. Ответ 200: {user}.
    POST /api/login — sign in. Body: {email, password}. Response 200: {user}.
    """
    data = _json_body()
    user = auth_service.authenticate(data.get('email'), data.get('password'))
    session.clear()
    session[SESSION_USER_KEY] = user.id
    return jsonify({'user': user.to_dict()})


@api.post('/logout')
def logout():
    """
    POST /api/logout — выход (очистка сессии). Ответ 200: {ok: true}.
    POST /api/logout — sign out (clears the session). Response 200: {ok: true}.
    """
    session.clear()
    return jsonify({'ok': True})


@api.get('/me')
def me():
    """
    GET /api/me — текущий пользователь или {user: null}.
    GET /api/me — current user or {user: null}.
    """
    user = _current_user()
    return jsonify({'user': user.to_dict() if user else None})


# ===== CARS / АВТОПАРК =====

@api.get('/cars')
def cars():
    """
    GET /api/cars — актуальный автопарк из БД (единый источник правды). Ответ: {cars: [...]}.
    GET /api/cars — current fleet from the DB (single source of truth). Response: {cars: [...]}.
    """
    return jsonify({'cars': [car.to_dict() for car in car_service.list_cars()]})


@api.get('/zones')
def zones():
    """
    GET /api/zones — зоны карты из data/zones.json (статичные справочные данные).
    GET /api/zones — map zones from data/zones.json (static reference data).
    """
    with open(current_app.config['ZONES_FILE'], 'r', encoding='utf-8') as zones_file:
        return jsonify(json.load(zones_file))


# ===== BOOKINGS / БРОНИРОВАНИЯ =====

@api.get('/bookings')
@login_required
def list_bookings(user):
    """
    GET /api/bookings — брони текущего пользователя, новые сверху.
    GET /api/bookings — current user's bookings, newest first.
    """
    return jsonify({'bookings': [b.to_dict() for b in booking_service.list_user_bookings(user)]})


@api.post('/bookings')
@login_required
def create_booking(user):
    """
    POST /api/bookings — создать бронь. Тело: {carId | car, tariff, date}. Ответ 201: {booking}.
    POST /api/bookings — create a booking. Body: {carId | car, tariff, date}. Response 201: {booking}.
    """
    data = _json_body()
    booking = booking_service.create_booking(
        user,
        car_id=data.get('carId'),
        car_name=data.get('car'),
        tariff=data.get('tariff', 'minute'),
        date=data.get('date'),
    )
    return jsonify({'booking': booking.to_dict()}), 201


# ===== RIDES / ПОЕЗДКИ =====

@api.get('/rides/active')
@login_required
def active_ride(user):
    """
    GET /api/rides/active — активная поездка с текущей стоимостью по серверу или {ride: null}.
    GET /api/rides/active — active ride with the server-side current cost, or {ride: null}.
    """
    ride = ride_service.get_active_ride(user)
    return jsonify({'ride': ride_service.ride_snapshot(ride) if ride else None})


@api.post('/rides/start')
@login_required
def start_ride(user):
    """
    POST /api/rides/start — начать поездку. Тело: {bookingId}. Время старта ставит сервер.
    POST /api/rides/start — start a ride. Body: {bookingId}. The server sets the start time.
    """
    data = _json_body()
    booking = ride_service.start_ride(user, data.get('bookingId'))
    return jsonify({'ride': ride_service.ride_snapshot(booking)})


@api.post('/rides/finish')
@login_required
def finish_ride(user):
    """
    POST /api/rides/finish — завершить поездку. Тело: {bookingId?}. Ответ: {ride} с total.
    POST /api/rides/finish — finish a ride. Body: {bookingId?}. Response: {ride} with total.
    """
    data = _json_body()
    booking = ride_service.finish_ride(user, data.get('bookingId'))
    return jsonify({'ride': ride_service.ride_snapshot(booking)})
